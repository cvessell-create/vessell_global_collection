// Copyright 2026 Christopher R. Vessell. SPDX-License-Identifier: GPL-3.0-or-later
#include <assert.h>
#include <stdio.h>
#include "diag_fields.h"

int main(void) {
    char values[DIAG_FIELDS][DIAG_VALUE_SIZE] = {{0}};
    assert(diag_collect(values, "firmware_version", "1.5.1"));
    assert(strcmp(values[1], "1.5.1") == 0);
    assert(diag_collect(values, "radio_stack_major", "1"));
    assert(!diag_collect(values, "hardware_uid", "private"));
    assert(!diag_collect(values, "radio_ble_mac", "private"));
    assert(!diag_collect(values, NULL, "value"));
    assert(!diag_collect(values, "firmware_version", ""));
    assert(!diag_collect(values, "firmware_version", "bad\nvalue"));
    assert(!diag_collect(values, "firmware_version",
                         "12345678901234567890123456789012"));
    assert(strcmp(values[1], "Invalid/too long") == 0);
    puts("Device diagnostic field checks passed");
    return 0;
}
