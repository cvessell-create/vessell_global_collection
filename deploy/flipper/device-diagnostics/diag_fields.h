// Copyright 2026 Christopher R. Vessell. SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <string.h>

#define DIAG_FIELDS 9
#define DIAG_VALUE_SIZE 32

static const char* const diag_keys[DIAG_FIELDS] = {
    "hardware_model", "firmware_version", "firmware_commit",
    "firmware_api_major", "firmware_api_minor", "radio_mode",
    "radio_stack_major", "radio_stack_minor", "radio_stack_sub",
};

static bool diag_collect(char values[DIAG_FIELDS][DIAG_VALUE_SIZE],
                         const char* key, const char* value) {
    if(!key || !value) return false;
    for(size_t i = 0; i < DIAG_FIELDS; ++i) {
        if(strcmp(key, diag_keys[i])) continue;
        size_t length = strlen(value);
        if(!length || length >= DIAG_VALUE_SIZE) {
            strcpy(values[i], "Invalid/too long");
            return false;
        }
        for(size_t j = 0; j < length; ++j) {
            if(value[j] < 32 || value[j] > 126) {
                strcpy(values[i], "Invalid characters");
                return false;
            }
        }
        memcpy(values[i], value, length + 1);
        return true;
    }
    return false;
}
