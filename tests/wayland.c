#define _GNU_SOURCE
#include <linux/input-event-codes.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>
#include <xkbcommon/xkbcommon.h>

#include "virtual-keyboard-unstable-v1.h"
#include "wlr-virtual-pointer-unstable-v1.h"
#include "xdg-shell.h"

static struct wl_display *display;
static struct wl_seat *seat;
static struct wl_compositor *compositor;
static struct wl_shm *shm;
static struct xdg_wm_base *wm;
static struct zwlr_virtual_pointer_manager_v1 *pointer_manager;
static struct zwp_virtual_keyboard_manager_v1 *keyboard_manager;
static struct zwlr_virtual_pointer_v1 *pointer;
static struct zwp_virtual_keyboard_v1 *keyboard;
static struct xkb_state *keys;
static bool pressed[KEY_MAX + 1], buttons[KEY_MAX + 1];
static struct wl_surface *surface;
static struct wl_buffer *buffer;
static int32_t surface_width, surface_height;

static void fail(const char *message) {
    fprintf(stderr, "%s\n", message);
    exit(EXIT_FAILURE);
}

static void sync_display(void) {
    if (wl_display_roundtrip(display) < 0)
        fail("Wayland roundtrip failed");
}

static void registry_add(void *data, struct wl_registry *registry, uint32_t name,
                         const char *interface, uint32_t version) {
    (void)data;
    (void)version;
    if (!strcmp(interface, wl_seat_interface.name) && !seat)
        seat = wl_registry_bind(registry, name, &wl_seat_interface, 1);
    else if (!strcmp(interface, wl_compositor_interface.name))
        compositor = wl_registry_bind(registry, name, &wl_compositor_interface, 1);
    else if (!strcmp(interface, wl_shm_interface.name))
        shm = wl_registry_bind(registry, name, &wl_shm_interface, 1);
    else if (!strcmp(interface, xdg_wm_base_interface.name))
        wm = wl_registry_bind(registry, name, &xdg_wm_base_interface, 1);
    else if (!strcmp(interface, zwlr_virtual_pointer_manager_v1_interface.name))
        pointer_manager = wl_registry_bind(registry, name, &zwlr_virtual_pointer_manager_v1_interface, 1);
    else if (!strcmp(interface, zwp_virtual_keyboard_manager_v1_interface.name))
        keyboard_manager = wl_registry_bind(registry, name, &zwp_virtual_keyboard_manager_v1_interface, 1);
}

static void registry_remove(void *data, struct wl_registry *registry, uint32_t name) {
    (void)data;
    (void)registry;
    (void)name;
}

static uint32_t timestamp(void) {
    struct timespec time;
    clock_gettime(CLOCK_MONOTONIC, &time);
    return (uint32_t)(time.tv_sec * 1000ULL + time.tv_nsec / 1000000);
}

static void send_key(unsigned code, bool down) {
    if (code > KEY_MAX)
        fail("Invalid key");
    pressed[code] = down;
    zwp_virtual_keyboard_v1_key(keyboard, timestamp(), code, down);
    if (xkb_state_update_key(keys, code + 8, down ? XKB_KEY_DOWN : XKB_KEY_UP)) {
        zwp_virtual_keyboard_v1_modifiers(keyboard,
            xkb_state_serialize_mods(keys, XKB_STATE_MODS_DEPRESSED),
            xkb_state_serialize_mods(keys, XKB_STATE_MODS_LATCHED),
            xkb_state_serialize_mods(keys, XKB_STATE_MODS_LOCKED),
            xkb_state_serialize_layout(keys, XKB_STATE_LAYOUT_EFFECTIVE));
    }
}

static void send_button(unsigned code, bool down) {
    if (code < BTN_MOUSE || code > BTN_TASK)
        fail("Invalid button");
    buttons[code] = down;
    zwlr_virtual_pointer_v1_button(pointer, timestamp(), code, down);
    zwlr_virtual_pointer_v1_frame(pointer);
}

static void drive(void) {
    if (!seat || !pointer_manager || !keyboard_manager)
        fail("Virtual pointer, virtual keyboard or seat unavailable");
    pointer = zwlr_virtual_pointer_manager_v1_create_virtual_pointer(pointer_manager, seat);
    keyboard = zwp_virtual_keyboard_manager_v1_create_virtual_keyboard(keyboard_manager, seat);
    struct xkb_context *context = xkb_context_new(XKB_CONTEXT_NO_FLAGS);
    const struct xkb_rule_names rules = {.layout = "us"};
    struct xkb_keymap *keymap = context ? xkb_keymap_new_from_names(context, &rules, XKB_KEYMAP_COMPILE_NO_FLAGS) : NULL;
    if (!keymap)
        fail("Cannot load XKB keymap");
    keys = xkb_state_new(keymap);
    char *map = xkb_keymap_get_as_string(keymap, XKB_KEYMAP_FORMAT_TEXT_V1);
    FILE *file = tmpfile();
    if (!keys || !map || !file)
        fail("Cannot create virtual keyboard");
    size_t size = strlen(map) + 1;
    if (fwrite(map, 1, size, file) != size || fflush(file) != 0)
        fail("Cannot write XKB keymap");
    zwp_virtual_keyboard_v1_keymap(keyboard, WL_KEYBOARD_KEYMAP_FORMAT_XKB_V1, fileno(file), size);
    sync_display();
    fclose(file);
    free(map);
    xkb_keymap_unref(keymap);
    xkb_context_unref(context);
    puts("ready");
    char line[128];
    while (fgets(line, sizeof(line), stdin)) {
        unsigned x, y, width, height;
        int delta;
        if (!strcmp(line, "sync\n")) {
            sync_display();
            puts("ok");
        } else if (sscanf(line, "move %u %u %u %u", &x, &y, &width, &height) == 4 && width && height) {
            zwlr_virtual_pointer_v1_motion_absolute(pointer, timestamp(), x, y, width, height);
            zwlr_virtual_pointer_v1_frame(pointer);
        } else if (sscanf(line, "key %u %u", &x, &y) == 2 && y <= 1) {
            send_key(x, y);
        } else if (sscanf(line, "button %u %u", &x, &y) == 2 && y <= 1) {
            send_button(x, y);
        } else if (sscanf(line, "scroll %d", &delta) == 1 && delta >= -100 && delta <= 100) {
            zwlr_virtual_pointer_v1_axis_source(pointer, WL_POINTER_AXIS_SOURCE_WHEEL);
            zwlr_virtual_pointer_v1_axis_discrete(pointer, timestamp(), WL_POINTER_AXIS_VERTICAL_SCROLL,
                                                 wl_fixed_from_int(15 * delta), delta);
            zwlr_virtual_pointer_v1_frame(pointer);
        } else {
            fail("Invalid input command");
        }
    }
    for (unsigned code = 0; code <= KEY_MAX; code++) {
        if (pressed[code])
            send_key(code, false);
        if (buttons[code])
            send_button(code, false);
    }
    zwlr_virtual_pointer_v1_destroy(pointer);
    zwp_virtual_keyboard_v1_destroy(keyboard);
    sync_display();
    xkb_state_unref(keys);
}

static void pointer_enter(void *data, struct wl_pointer *device, uint32_t serial,
                          struct wl_surface *window, wl_fixed_t x, wl_fixed_t y) {
    (void)data; (void)device; (void)serial; (void)window; (void)x; (void)y;
    puts("pointer enter");
}

static void pointer_leave(void *data, struct wl_pointer *device, uint32_t serial, struct wl_surface *window) {
    (void)data; (void)device; (void)serial; (void)window;
    puts("pointer leave");
}

static void pointer_motion(void *data, struct wl_pointer *device, uint32_t time, wl_fixed_t x, wl_fixed_t y) {
    (void)data; (void)device; (void)time; (void)x; (void)y;
}

static void pointer_button(void *data, struct wl_pointer *device, uint32_t serial, uint32_t time,
                           uint32_t button, uint32_t state) {
    (void)data; (void)device; (void)serial; (void)time;
    printf("button %u %u\n", button, state);
}

static void pointer_axis(void *data, struct wl_pointer *device, uint32_t time, uint32_t axis, wl_fixed_t value) {
    (void)data; (void)device; (void)time;
    printf("axis %u %d\n", axis, wl_fixed_to_int(value));
}

static const struct wl_pointer_listener pointer_listener = {
    .enter = pointer_enter, .leave = pointer_leave, .motion = pointer_motion,
    .button = pointer_button, .axis = pointer_axis
};

static void keyboard_keymap(void *data, struct wl_keyboard *device, uint32_t format, int32_t fd, uint32_t size) {
    (void)data; (void)device; (void)format; (void)size;
    close(fd);
}

static void keyboard_enter(void *data, struct wl_keyboard *device, uint32_t serial,
                           struct wl_surface *window, struct wl_array *held) {
    (void)data; (void)device; (void)serial; (void)window; (void)held;
    puts("keyboard enter");
}

static void keyboard_leave(void *data, struct wl_keyboard *device, uint32_t serial, struct wl_surface *window) {
    (void)data; (void)device; (void)serial; (void)window;
    puts("keyboard leave");
}

static void keyboard_key(void *data, struct wl_keyboard *device, uint32_t serial, uint32_t time,
                         uint32_t key, uint32_t state) {
    (void)data; (void)device; (void)serial; (void)time;
    printf("key %u %u\n", key, state);
}

static void keyboard_modifiers(void *data, struct wl_keyboard *device, uint32_t serial, uint32_t depressed,
                               uint32_t latched, uint32_t locked, uint32_t group) {
    (void)data; (void)device; (void)serial; (void)latched; (void)locked; (void)group;
    printf("mods %u\n", depressed);
}

static const struct wl_keyboard_listener keyboard_listener = {
    .keymap = keyboard_keymap, .enter = keyboard_enter, .leave = keyboard_leave,
    .key = keyboard_key, .modifiers = keyboard_modifiers
};

static void seat_add(void *data, struct wl_seat *device, uint32_t capabilities) {
    (void)data;
    static bool has_pointer, has_keyboard;
    if ((capabilities & WL_SEAT_CAPABILITY_POINTER) && !has_pointer) {
        wl_pointer_add_listener(wl_seat_get_pointer(device), &pointer_listener, NULL);
        has_pointer = true;
    }
    if ((capabilities & WL_SEAT_CAPABILITY_KEYBOARD) && !has_keyboard) {
        wl_keyboard_add_listener(wl_seat_get_keyboard(device), &keyboard_listener, NULL);
        has_keyboard = true;
    }
}

static void ping(void *data, struct xdg_wm_base *base, uint32_t serial) {
    (void)data;
    xdg_wm_base_pong(base, serial);
}

static void resize(void *data, struct xdg_toplevel *window, int32_t width, int32_t height, struct wl_array *states) {
    (void)data; (void)window; (void)states;
    if (!width) width = 320;
    if (!height) height = 200;
    if (width <= 0 || height <= 0 || width > INT32_MAX / 4 / height)
        fail("Invalid fixture size");
    if (surface_width == width && surface_height == height)
        return;
    surface_width = width;
    surface_height = height;
    if (buffer)
        wl_buffer_destroy(buffer);
    int fd = memfd_create("fixture", MFD_CLOEXEC);
    const size_t size = width * height * 4;
    if (fd < 0 || ftruncate(fd, size) != 0)
        fail("Cannot allocate fixture buffer");
    uint32_t *pixels = mmap(NULL, size, PROT_WRITE, MAP_SHARED, fd, 0);
    if (pixels == MAP_FAILED)
        fail("Cannot map fixture buffer");
    for (size_t i = 0; i < size / sizeof(*pixels); i++)
        pixels[i] = i % width < (size_t)width / 2 ? 0xFF246A83 : 0xFFCC572D;
    munmap(pixels, size);
    struct wl_shm_pool *pool = wl_shm_create_pool(shm, fd, size);
    buffer = wl_shm_pool_create_buffer(pool, 0, width, height, width * 4, WL_SHM_FORMAT_XRGB8888);
    wl_shm_pool_destroy(pool);
    close(fd);
}

static void configure(void *data, struct xdg_surface *window, uint32_t serial) {
    (void)data;
    xdg_surface_ack_configure(window, serial);
    wl_surface_attach(surface, buffer, 0, 0);
    wl_surface_damage(surface, 0, 0, surface_width, surface_height);
    wl_surface_commit(surface);
}

static void close_window(void *data, struct xdg_toplevel *window) {
    (void)data; (void)window;
    exit(EXIT_SUCCESS);
}

static void fixture(const char *title) {
    if (!seat || !compositor || !shm || !wm)
        fail("Fixture Wayland globals unavailable");
    static const struct wl_seat_listener seat_listener = {.capabilities = seat_add};
    static const struct xdg_wm_base_listener wm_listener = {.ping = ping};
    static const struct xdg_surface_listener surface_listener = {.configure = configure};
    static const struct xdg_toplevel_listener window_listener = {.configure = resize, .close = close_window};
    wl_seat_add_listener(seat, &seat_listener, NULL);
    xdg_wm_base_add_listener(wm, &wm_listener, NULL);
    surface = wl_compositor_create_surface(compositor);
    struct xdg_surface *window = xdg_wm_base_get_xdg_surface(wm, surface);
    xdg_surface_add_listener(window, &surface_listener, NULL);
    struct xdg_toplevel *toplevel = xdg_surface_get_toplevel(window);
    xdg_toplevel_add_listener(toplevel, &window_listener, NULL);
    xdg_toplevel_set_app_id(toplevel, "ii-test-fixture");
    xdg_toplevel_set_title(toplevel, title);
    wl_surface_commit(surface);
    while (wl_display_dispatch(display) >= 0) {}
    fail("Fixture disconnected from Wayland");
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    display = wl_display_connect(NULL);
    if (!display)
        fail("Cannot connect to test Wayland display");
    static const struct wl_registry_listener registry_listener = {
        .global = registry_add, .global_remove = registry_remove
    };
    struct wl_registry *registry = wl_display_get_registry(display);
    wl_registry_add_listener(registry, &registry_listener, NULL);
    sync_display();
    if (argc == 2 && !strcmp(argv[1], "driver"))
        drive();
    else if (argc == 3 && !strcmp(argv[1], "fixture"))
        fixture(argv[2]);
    else
        fail("Expected driver or fixture TITLE");
    wl_display_disconnect(display);
    return EXIT_SUCCESS;
}
