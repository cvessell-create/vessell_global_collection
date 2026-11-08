// Copyright 2026 Christopher R. Vessell. SPDX-License-Identifier: GPL-3.0-or-later
#include <furi.h>
#include <furi_hal_bt.h>
#include <furi_hal_info.h>
#include <gui/gui.h>
#include <gui/view_port.h>
#include <input/input.h>
#include <stdio.h>
#include "diag_fields.h"

typedef struct {
    FuriMutex* mutex;
    FuriMessageQueue* input;
    char values[DIAG_FIELDS][DIAG_VALUE_SIZE];
    bool alive, active, supported;
    unsigned int page;
} Diagnostics;

static void collect(const char* key, const char* value, bool last, void* context) {
    UNUSED(last);
    Diagnostics* diagnostics = context;
    diag_collect(diagnostics->values, key, value);
}

static void refresh(Diagnostics* diagnostics) {
    furi_mutex_acquire(diagnostics->mutex, FuriWaitForever);
    for(size_t i = 0; i < DIAG_FIELDS; ++i) strcpy(diagnostics->values[i], "Not reported");
    furi_hal_info_get(collect, '_', diagnostics);
    diagnostics->alive = furi_hal_bt_is_alive();
    diagnostics->active = furi_hal_bt_is_active();
    diagnostics->supported = furi_hal_bt_is_gatt_gap_supported();
    FURI_LOG_I("VFDiag", "Refresh firmware=%s BLE_alive=%u BLE_active=%u",
               diagnostics->values[1], diagnostics->alive, diagnostics->active);
    furi_mutex_release(diagnostics->mutex);
}

static void draw(Canvas* canvas, void* context) {
    Diagnostics* diagnostics = context;
    furi_mutex_acquire(diagnostics->mutex, FuriWaitForever);
    canvas_clear(canvas);
    canvas_set_font(canvas, FontSecondary);
    char line[104];
    if(diagnostics->page == 0) {
        canvas_draw_str(canvas, 0, 10, "Vessell: own device");
        canvas_draw_str(canvas, 0, 23, diagnostics->values[0]);
        snprintf(line, sizeof(line), "Firmware: %s", diagnostics->values[1]);
        canvas_draw_str(canvas, 0, 36, line);
        snprintf(line, sizeof(line), "Commit: %s", diagnostics->values[2]);
        canvas_draw_str(canvas, 0, 49, line);
    } else if(diagnostics->page == 1) {
        canvas_draw_str(canvas, 0, 10, "Own Bluetooth / BLE");
        snprintf(line, sizeof(line), "Radio alive: %s", diagnostics->alive ? "Yes" : "No");
        canvas_draw_str(canvas, 0, 23, line);
        snprintf(line, sizeof(line), "Adv/connected: %s", diagnostics->active ? "Active" : "Inactive");
        canvas_draw_str(canvas, 0, 36, line);
        snprintf(line, sizeof(line), "GATT/GAP: %s", diagnostics->supported ? "Supported" : "Unavailable");
        canvas_draw_str(canvas, 0, 49, line);
    } else {
        canvas_draw_str(canvas, 0, 10, "Local stack / API");
        snprintf(line, sizeof(line), "API: %s.%s", diagnostics->values[3], diagnostics->values[4]);
        canvas_draw_str(canvas, 0, 23, line);
        snprintf(line, sizeof(line), "Mode: %s", diagnostics->values[5]);
        canvas_draw_str(canvas, 0, 36, line);
        snprintf(line, sizeof(line), "BLE: %s.%s.%s",
                 diagnostics->values[6], diagnostics->values[7], diagnostics->values[8]);
        canvas_draw_str(canvas, 0, 49, line);
    }
    canvas_draw_str(canvas, 0, 62, "L/R page  OK refresh  BACK");
    furi_mutex_release(diagnostics->mutex);
}

static void input(InputEvent* event, void* context) {
    Diagnostics* diagnostics = context;
    if(event->type == InputTypeShort &&
       furi_message_queue_put(diagnostics->input, &event->key, 0) != FuriStatusOk) {
        FURI_LOG_W("VFDiag", "Input queue full; press again");
    }
}

int32_t vessell_device_diag_app(void* context) {
    UNUSED(context);
    Diagnostics* diagnostics = malloc(sizeof(Diagnostics));
    furi_check(diagnostics);
    memset(diagnostics, 0, sizeof(Diagnostics));
    diagnostics->mutex = furi_mutex_alloc(FuriMutexTypeNormal);
    diagnostics->input = furi_message_queue_alloc(8, sizeof(InputKey));
    refresh(diagnostics);
    ViewPort* view = view_port_alloc();
    view_port_draw_callback_set(view, draw, diagnostics);
    view_port_input_callback_set(view, input, diagnostics);
    Gui* gui = furi_record_open(RECORD_GUI);
    gui_add_view_port(gui, view, GuiLayerFullscreen);
    FURI_LOG_I("VFDiag", "Standalone diagnostic app started");
    while(true) {
        InputKey key;
        if(furi_message_queue_get(diagnostics->input, &key, FuriWaitForever) != FuriStatusOk) {
            FURI_LOG_E("VFDiag", "Input queue read failed");
            break;
        }
        if(key == InputKeyBack) break;
        if(key == InputKeyOk) {
            refresh(diagnostics);
        } else if(key == InputKeyLeft || key == InputKeyRight) {
            furi_mutex_acquire(diagnostics->mutex, FuriWaitForever);
            diagnostics->page = (diagnostics->page + (key == InputKeyRight ? 1 : 2)) % 3;
            furi_mutex_release(diagnostics->mutex);
        }
        view_port_update(view);
    }
    gui_remove_view_port(gui, view);
    view_port_free(view);
    furi_record_close(RECORD_GUI);
    furi_message_queue_free(diagnostics->input);
    furi_mutex_free(diagnostics->mutex);
    free(diagnostics);
    FURI_LOG_I("VFDiag", "Standalone diagnostic app stopped");
    return 0;
}
