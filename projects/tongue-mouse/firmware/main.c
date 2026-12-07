
#include <zephyr/kernel.h>
#include <zephyr/device.h>
#include <zephyr/drivers/i2c.h>
#include <zephyr/sys/printk.h>
#include <zephyr/bluetooth/bluetooth.h>
#include <zephyr/bluetooth/conn.h>
#include <zephyr/bluetooth/gatt.h>
#include <zephyr/bluetooth/uuid.h>
#include <zephyr/bluetooth/services/bas.h>
#include <bluetooth/services/hids.h>

#include <stdint.h>
#include <stdbool.h>
#include <errno.h>

/* ========================================
 * 1. MPU6050 CONFIGURATION
 * ======================================== */

#define MPU6050_ADDR       0x68
#define I2C_NODE           DT_NODELABEL(i2c1)

#define REG_WHO_AM_I       0x75
#define REG_PWR_MGMT_1     0x6B
#define REG_PWR_MGMT_2     0x6C
#define REG_ACCEL_CONFIG   0x1C
#define REG_GYRO_CONFIG    0x1B
#define REG_CONFIG         0x1A
#define REG_ACCEL_XOUT_H   0x3B

static const struct device *i2c_dev =
    DEVICE_DT_GET(I2C_NODE);

/* ========================================
 * 2. CURSOR SENSITIVITY
 * ======================================== */

/* Adjust these values after testing */
#define DEADZONE_RAW       300
#define RAW_PER_STEP       220
#define MAX_MOUSE_STEP     12

#define INVERT_X           0
#define INVERT_Y           1

#define SAMPLE_INTERVAL_MS 20

static int32_t baseline_x = 0;
static int32_t baseline_y = 0;

static int32_t filtered_x = 0;
static int32_t filtered_y = 0;

/* ========================================
 * 3. BLUETOOTH HID
 * ======================================== */

/* Mouse report:
 * Byte 0 = buttons
 * Byte 1 = X movement
 * Byte 2 = Y movement
 */
#define MOUSE_REPORT_LEN 3
#define MOUSE_REPORT_ID  1

BT_HIDS_DEF(hids_obj, MOUSE_REPORT_LEN);

static struct bt_conn *current_conn;
static bool boot_mode = false;

K_MUTEX_DEFINE(conn_mutex);

/* HID report descriptor */
static const uint8_t mouse_report_map[] = {
    0x05, 0x01,       /* Generic Desktop */
    0x09, 0x02,       /* Mouse */
    0xA1, 0x01,       /* Application Collection */
    0x85, 0x01,       /* Report ID 1 */

    0x09, 0x01,       /* Pointer */
    0xA1, 0x00,       /* Physical Collection */

    0x05, 0x09,       /* Buttons */
    0x19, 0x01,       /* Button 1 */
    0x29, 0x03,       /* Button 3 */
    0x15, 0x00,       /* Minimum 0 */
    0x25, 0x01,       /* Maximum 1 */
    0x95, 0x03,       /* Three buttons */
    0x75, 0x01,       /* One bit each */
    0x81, 0x02,       /* Button data */

    0x95, 0x01,       /* Padding count */
    0x75, 0x05,       /* Padding size */
    0x81, 0x03,       /* Padding */

    0x05, 0x01,       /* Generic Desktop */
    0x09, 0x30,       /* X axis */
    0x09, 0x31,       /* Y axis */
    0x15, 0x81,       /* Minimum -127 */
    0x25, 0x7F,       /* Maximum +127 */
    0x75, 0x08,       /* 8 bits */
    0x95, 0x02,       /* Two axes */
    0x81, 0x06,       /* Relative movement */

    0xC0,             /* End Physical */
    0xC0              /* End Application */
};

/* Bluetooth advertising */
static const struct bt_data ad[] = {
    BT_DATA_BYTES(BT_DATA_FLAGS,
        BT_LE_AD_GENERAL | BT_LE_AD_NO_BREDR),

    BT_DATA_BYTES(BT_DATA_GAP_APPEARANCE,
        (CONFIG_BT_DEVICE_APPEARANCE & 0xff),
        (CONFIG_BT_DEVICE_APPEARANCE >> 8) & 0xff),

    BT_DATA_BYTES(BT_DATA_UUID16_ALL,
        BT_UUID_16_ENCODE(BT_UUID_HIDS_VAL),
        BT_UUID_16_ENCODE(BT_UUID_BAS_VAL))
};

static const struct bt_data sd[] = {
    BT_DATA(
        BT_DATA_NAME_COMPLETE,
        CONFIG_BT_DEVICE_NAME,
        sizeof(CONFIG_BT_DEVICE_NAME) - 1
    )
};

/* ========================================
 * 4. MPU6050 FUNCTIONS
 * ======================================== */

static int16_t to_int16(uint8_t high, uint8_t low)
{
    return (int16_t)(((uint16_t)high << 8) | low);
}

static int mpu_write_reg(uint8_t reg, uint8_t value)
{
    uint8_t data[2] = {reg, value};

    return i2c_write(i2c_dev, data, 2, MPU6050_ADDR);
}

static int read_accel(int16_t *ax, int16_t *ay,
                      int16_t *az)
{
    uint8_t reg = REG_ACCEL_XOUT_H;
    uint8_t raw[6];

    int ret = i2c_write_read(
        i2c_dev, MPU6050_ADDR,
        &reg, 1, raw, sizeof(raw)
    );

    if (ret != 0) {
        return ret;
    }

    *ax = to_int16(raw[0], raw[1]);
    *ay = to_int16(raw[2], raw[3]);
    *az = to_int16(raw[4], raw[5]);

    return 0;
}

static int mpu_init(void)
{
    if (!device_is_ready(i2c_dev)) {
        printk("I2C not ready\n");
        return -ENODEV;
    }

    uint8_t reg = REG_WHO_AM_I;
    uint8_t id = 0;

    int ret = i2c_write_read(
        i2c_dev, MPU6050_ADDR,
        &reg, 1, &id, 1
    );

    if (ret != 0 || id != 0x68) {
        printk("MPU6050 detection failed\n");
        return -ENODEV;
    }

    printk("MPU6050 detected: 0x%02X\n", id);

    /* Wake sensor */
    ret = mpu_write_reg(REG_PWR_MGMT_1, 0x00);
    if (ret) return ret;

    k_msleep(200);

    /* Enable all axes */
    ret = mpu_write_reg(REG_PWR_MGMT_2, 0x00);
    if (ret) return ret;

    /* Accelerometer +/-2g */
    ret = mpu_write_reg(REG_ACCEL_CONFIG, 0x00);
    if (ret) return ret;

    /* Gyroscope +/-250 deg/s */
    ret = mpu_write_reg(REG_GYRO_CONFIG, 0x00);
    if (ret) return ret;

    /* Digital low-pass filter */
    ret = mpu_write_reg(REG_CONFIG, 0x03);
    if (ret) return ret;

    k_msleep(200);

    printk("MPU6050 initialized\n");
    return 0;
}

/* ========================================
 * 5. NEUTRAL POSITION CALIBRATION
 * ======================================== */

static int calibrate_neutral_position(void)
{
    int16_t ax, ay, az;
    int32_t sum_x = 0;
    int32_t sum_y = 0;
    int valid = 0;

    printk("Keep the sensor in neutral position\n");

    k_msleep(2000);

    for (int i = 0; i < 100; i++) {

        if (read_accel(&ax, &ay, &az) == 0) {
            sum_x += ax;
            sum_y += ay;
            valid++;
        }

        k_msleep(10);
    }

    if (valid < 80) {
        printk("Neutral calibration failed\n");
        return -EIO;
    }

    baseline_x = sum_x / valid;
    baseline_y = sum_y / valid;

    filtered_x = baseline_x;
    filtered_y = baseline_y;

    printk("Neutral position saved\n");
    printk("Baseline X=%d Y=%d\n",
           (int)baseline_x, (int)baseline_y);

    return 0;
}

/* ========================================
 * 6. SENSOR TO CURSOR CONVERSION
 * ======================================== */

static int8_t calculate_movement(int32_t difference)
{
    if (difference > DEADZONE_RAW) {
        difference -= DEADZONE_RAW;
    }
    else if (difference < -DEADZONE_RAW) {
        difference += DEADZONE_RAW;
    }
    else {
        return 0;
    }

    int32_t movement = difference / RAW_PER_STEP;

    if (movement > MAX_MOUSE_STEP) {
        movement = MAX_MOUSE_STEP;
    }

    if (movement < -MAX_MOUSE_STEP) {
        movement = -MAX_MOUSE_STEP;
    }

    return (int8_t)movement;
}

/* ========================================
 * 7. BLUETOOTH HID INITIALIZATION
 * ======================================== */

static void protocol_mode_changed(
    enum bt_hids_pm_evt evt,
    struct bt_conn *conn)
{
    ARG_UNUSED(conn);

    k_mutex_lock(&conn_mutex, K_FOREVER);

    if (evt == BT_HIDS_PM_EVT_BOOT_MODE_ENTERED) {
        boot_mode = true;
    }
    else if (evt == BT_HIDS_PM_EVT_REPORT_MODE_ENTERED) {
        boot_mode = false;
    }

    k_mutex_unlock(&conn_mutex);
}

static int hid_init(void)
{
    struct bt_hids_init_param params = {0};

    params.rep_map.data = mouse_report_map;
    params.rep_map.size = sizeof(mouse_report_map);

    params.info.bcd_hid = 0x0101;
    params.info.b_country_code = 0;
    params.info.flags = BT_HIDS_NORMALLY_CONNECTABLE;

    params.inp_rep_group_init.reports[0].id =
        MOUSE_REPORT_ID;

    params.inp_rep_group_init.reports[0].size =
        MOUSE_REPORT_LEN;

    params.inp_rep_group_init.cnt = 1;

    params.is_mouse = true;
    params.pm_evt_handler = protocol_mode_changed;

    return bt_hids_init(&hids_obj, &params);
}

/* ========================================
 * 8. BLUETOOTH CONNECTION
 * ======================================== */

static void advertising_work_handler(struct k_work *work)
{
    ARG_UNUSED(work);

    int err = bt_le_adv_start(
        BT_LE_ADV_CONN_FAST_2,
        ad, ARRAY_SIZE(ad),
        sd, ARRAY_SIZE(sd)
    );

    if (err) {
        printk("Advertising failed: %d\n", err);
    }
    else {
        printk("Bluetooth advertising started\n");
    }
}

K_WORK_DEFINE(adv_work, advertising_work_handler);

static void connected(struct bt_conn *conn, uint8_t err)
{
    if (err) {
        printk("Connection failed: %u\n", err);
        k_work_submit(&adv_work);
        return;
    }

    printk("Bluetooth connected\n");

    err = bt_hids_connected(&hids_obj, conn);

    if (err) {
        printk("HID connection failed: %d\n", err);
        return;
    }

    k_mutex_lock(&conn_mutex, K_FOREVER);
    current_conn = bt_conn_ref(conn);
    boot_mode = false;
    k_mutex_unlock(&conn_mutex);

    err = bt_conn_set_security(conn, BT_SECURITY_L2);

    if (err) {
        printk("Security request returned: %d\n", err);
    }
}

static void disconnected(struct bt_conn *conn,
                         uint8_t reason)
{
    printk("Bluetooth disconnected: %u\n", reason);

    bt_hids_disconnected(&hids_obj, conn);

    struct bt_conn *old_conn = NULL;

    k_mutex_lock(&conn_mutex, K_FOREVER);

    if (current_conn == conn) {
        old_conn = current_conn;
        current_conn = NULL;
    }

    k_mutex_unlock(&conn_mutex);

    if (old_conn) {
        bt_conn_unref(old_conn);
    }

    k_work_submit(&adv_work);
}

BT_CONN_CB_DEFINE(conn_callbacks) = {
    .connected = connected,
    .disconnected = disconnected,
};

/* Demo-only automatic numeric confirmation */
static void passkey_confirm(struct bt_conn *conn,
                            unsigned int passkey)
{
    printk("Pairing passkey: %06u\n", passkey);
    printk("Auto-confirming for demo\n");

    bt_conn_auth_passkey_confirm(conn);
}

static void passkey_display(struct bt_conn *conn,
                            unsigned int passkey)
{
    ARG_UNUSED(conn);
    printk("Bluetooth passkey: %06u\n", passkey);
}

static struct bt_conn_auth_cb auth_callbacks = {
    .passkey_display = passkey_display,
    .passkey_confirm = passkey_confirm,
};

/* ========================================
 * 9. SEND MOUSE MOVEMENT
 * ======================================== */

static void send_mouse_movement(int8_t x, int8_t y)
{
    struct bt_conn *conn = NULL;
    bool use_boot_mode = false;

    if (x == 0 && y == 0) {
        return;
    }

    k_mutex_lock(&conn_mutex, K_FOREVER);

    if (current_conn) {
        conn = bt_conn_ref(current_conn);
        use_boot_mode = boot_mode;
    }

    k_mutex_unlock(&conn_mutex);

    if (!conn) {
        return;
    }

    if (bt_conn_get_security(conn) < BT_SECURITY_L2) {
        bt_conn_unref(conn);
        return;
    }

    if (use_boot_mode) {

        bt_hids_boot_mouse_inp_rep_send(
            &hids_obj, conn,
            NULL, x, y, NULL
        );

    } else {

        uint8_t report[MOUSE_REPORT_LEN] = {
            0x00,
            (uint8_t)x,
            (uint8_t)y
        };

        bt_hids_inp_rep_send(
            &hids_obj, conn,
            0,
            report,
            sizeof(report),
            NULL
        );
    }

    bt_conn_unref(conn);
}

/* ========================================
 * 10. MAIN FUNCTION
 * ======================================== */

int main(void)
{
    int err;
    int16_t ax, ay, az;

    printk("\nMPU6050 Bluetooth Mouse Starting\n");

    /* Initialize MPU6050 */
    err = mpu_init();

    if (err) {
        printk("MPU6050 initialization failed\n");
        return 0;
    }

    /* Set temporary neutral position */
    err = calibrate_neutral_position();

    if (err) {
        return 0;
    }

    /* Initialize Bluetooth HID */
    err = hid_init();

    if (err) {
        printk("HID initialization failed: %d\n", err);
        return 0;
    }

    /* Register pairing callbacks */
    err = bt_conn_auth_cb_register(&auth_callbacks);

    if (err) {
        printk("Pairing setup failed: %d\n", err);
        return 0;
    }

    /* Enable Bluetooth */
    err = bt_enable(NULL);

    if (err) {
        printk("Bluetooth init failed: %d\n", err);
        return 0;
    }

    printk("Bluetooth initialized\n");
    printk("Device name: MPU6050_Mouse\n");

    k_work_submit(&adv_work);

    /* Continuously read sensor and move cursor */
    while (1) {

        if (read_accel(&ax, &ay, &az) == 0) {

            /* Low-pass filtering */
            filtered_x =
                (3 * filtered_x + ax) / 4;

            filtered_y =
                (3 * filtered_y + ay) / 4;

            /* Movement relative to neutral position */
            int32_t diff_x = filtered_x - baseline_x;
            int32_t diff_y = filtered_y - baseline_y;

            /* Calculate cursor movement */
            int8_t mouse_x = calculate_movement(diff_x);
            int8_t mouse_y = calculate_movement(diff_y);

            /* Invert direction if needed */
            if (INVERT_X) {
                mouse_x = -mouse_x;
            }

            if (INVERT_Y) {
                mouse_y = -mouse_y;
            }

            /* Send through Bluetooth */
            send_mouse_movement(mouse_x, mouse_y);
        }

        k_msleep(SAMPLE_INTERVAL_MS);
    }

    return 0;
}
