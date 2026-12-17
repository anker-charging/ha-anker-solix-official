# Anker Solix Official Integration for Home Assistant

[![HACS Badge](https://img.shields.io/badge/HACS-Default-41BDF5.svg)](https://github.com/hacs/integration)
[![GitHub Release](https://img.shields.io/github/release/anker-charging/ha-anker-solix-official.svg)](https://github.com/anker-charging/ha-anker-solix-official/releases)
[![License](https://img.shields.io/github/license/anker-charging/ha-anker-solix-official.svg)](LICENSE)

The **official** Home Assistant integration for [Anker Solix](https://www.ankersolix.com/eu) devices, developed and maintained by Anker Innovations.

This integration connects to your Anker Solix devices **locally** via Modbus TCP on your home network. All communication stays on your LAN — no cloud servers, no API keys, no internet dependency.

## Features

- **Local Modbus TCP** — Direct communication over LAN, no cloud dependency, no internet required
- **Real-time monitoring** — Live device status, power metrics, and diagnostics updated every 5 seconds
- **Device control** — Operating mode switching, power setpoints, and output control via Home Assistant UI

## Preview

<img src="preview/ha_data.jpg" width="800">

## Supported Devices

This integration is built for select Anker Solix products, designed to take full advantage of their enhanced local Modbus TCP capabilities.

| Device | Firmware Support |
|--------|-----------------|
| Anker SOLIX Smart Plug | Coming Soon |
| Anker SOLIX Smart Plug Gen 2 | Firmware 0.0.8.4+ |
| Anker SOLIX Solarbank Max AC | All Firmware Versions |
| Anker SOLIX Solarbank Max | All Firmware Versions |
| Anker SOLIX XE AC | All Firmware Versions |
| Anker SOLIX XE | All Firmware Versions |
| Anker SOLIX Solarbank 4 E5000 Pro | All Firmware Versions |
| Anker SOLIX Smart Meter Gen 2 | All Firmware Versions |
| Anker SOLIX P1 Meter | Firmware 3.0.0.2+ |
| Anker SOLIX Power Dock | Firmware 1.0.3.0+ |

More Anker Solix devices are being added progressively. Stay tuned for updates.

### Modbus Protocol Documentation

Great news for Home Assistant users! We have officially released the Modbus protocol documentation on our Support page. You can access the external link here:

[Modbus Protocol Documentation](https://support.ankersolix.com/s/downloads?location=/000039871/en_US/000039871.pdf)

Currently Supported Models:

- Anker SOLIX Solarbank Max AC
- Anker SOLIX Solarbank Max
- Anker SOLIX XE AC
- Anker SOLIX XE

### Other Anker Solix Products

Due to current product roadmap prioritization, this project focuses on select Anker SOLIX products to ensure stability, compatibility, and feature completeness. The following products are not part of the active integration scope. Anker provides official Modbus protocol documentation for reference:

| Product | Modbus Documentation |
|---------|---------------------|
| Anker SOLIX X1 Series | [Modbus Protocol Reference](https://support.ankersolix.com/s/article/Anker-SOLIX-X1-Series-Modbus-Protocol) |
| Anker SOLIX V1 Smart EV Charger | [Modbus Protocol Reference](https://support.ankersolix.com/s/article/Anker-SOLIX-V1-Smart-EV-Charger-Modbus-Protocol) |

## Prerequisites: Enable Modbus TCP in Anker App

Before setting up this integration, you must enable Modbus TCP on your device through the Anker App.

**Step 1:** Open the Anker App and go to the **Devices** tab. Select your device.

<img src="preview/anker_app1.jpg" width="300">

**Step 2:** Tap the **Settings** icon (gear icon in the top right corner) to enter the device settings page.

<img src="preview/anker_app2.jpg" width="300">

**Step 3:** Tap **Three‑Party Control Settings**.

<img src="preview/anker_app3.jpg" width="300">

**Step 4:** Enable the **Modbus TCP** toggle. Note down the **IP address** displayed — you will need it when adding the integration in Home Assistant.

<img src="preview/anker_app4.jpg" width="300">

## Installation

### HACS (Recommended)

1. Open **HACS** in Home Assistant
2. Go to **Integrations** and click **+**
3. Search for **Anker Solix Official**
4. Click **Install** and restart Home Assistant

### Manual

1. Download the [latest release](https://github.com/anker-charging/ha-anker-solix-official/releases)
2. Copy `custom_components/anker_solix_official/` into your Home Assistant `config/custom_components/` directory
3. Restart Home Assistant

## Setup

1. Go to **Settings** > **Devices & Services**
2. Click **Add Integration**
3. Search for **Anker Solix Official**
4. Enter your device's local IP address (Modbus TCP port 502 is used by default)
5. The integration auto-detects the device model and loads the matching configuration

## FAQ

**What network port does this use?**
Modbus TCP on port 502 (standard Modbus port).

**How often does data refresh?**
Every 5 seconds via local polling.

**Can't connect to my device?**
Check that: the device is powered on and on the same network, the IP address is correct, Modbus TCP is enabled on the device, and no firewall is blocking port 502.

**The Communication Settings option is greyed out and cannot be tapped?**
Possible reasons:
1. The device has been added to a power station — you need to configure it from the power station settings page instead
2. The device is currently offline — wait for the device to come back online
3. The device firmware does not support this feature — check for firmware updates in the Anker App

**Will Home Assistant control conflict with Anker App control?**
- When "Third-Party Controlled" mode is enabled, the device will execute commands from Home Assistant
- When "Third-Party Controlled" mode is disabled, the device will follow the mode set in the Anker App
- It is recommended to clearly define your control method to avoid frequent switching

**Can I control multiple devices?**
Yes. You can add multiple Anker devices in Home Assistant, each configured and controlled independently.

**Can I use the Anker App and Home Assistant at the same time?**
- Yes, both can be used simultaneously, but be aware of control priority
- When "Third-Party Controlled" mode is enabled, Home Assistant commands take higher priority
- Recommended division of responsibilities:
  - **Anker App**: Device configuration, firmware updates, detailed statistics
  - **Home Assistant**: Daily automation, control, and monitoring
- Avoid modifying the same parameter on both platforms simultaneously, as this may cause conflicts

**Q: How does low input power (e.g., below 100W) affect system operation?**

A: The optimal operating range for the device's input power is generally above 100W. While the device can still operate at extremely low input power, the control accuracy for "power regulation" and "scheduling commands" may slightly decrease. (For example, if you set the discharge power to 50W, the actual output might fluctuate between 40W and 60W). This is a normal physical characteristic of electrical equipment. This deviation will automatically disappear as the input power increases.

**Q: Why is there a discrepancy between the data in the App and the data in HA (Home Assistant)?**

A: This is due to different data sources and does not indicate a device malfunction.

- **App Data**: Calculated by the cloud server at 5-minute intervals after the "power plant is created".
- **HA Data**: Raw data fetched directly from the local device hardware's own statistics.

Because the tracking start times and refresh rates differ, a reasonable discrepancy between the two platforms is completely normal.

**Q: Why can't I control or enable grid feed-in (export) through Home Assistant?**

A: This is mainly due to local regulations and hardware requirements:

- To comply with regulations in certain countries/regions (Italy, Spain, Thailand, Vietnam, and the Philippines), the grid feed-in feature is disabled by default.
- If the system is not connected to a smart meter, it physically cannot achieve precise grid feed-in.

**Solution:** The feed-in function cannot be forcefully enabled directly within HA. Please go to the Anker App, manually turn on the "Grid Feed-in" switch in the settings, or ensure that your power station has successfully added and bound to a smart meter. Once configured in the Anker App, HA will be able to sync and control it normally.

**Q: Why does the device ignore HA commands, suddenly interrupt discharging, and start charging at full power?**

A: This typically happens when the system triggers one of the following mechanisms: the battery level drops below the preset Backup SOC, an SOC Calibration is in progress, "Fast Charging" is enabled, or "Storm Guard" is activated.

These are the core backup protection and battery maintenance strategies of the Anker energy storage system. They have the highest priority and will override any third-party control commands (such as Home Assistant). Once triggered, the system forces a halt to the current discharge plan and charges the battery at full power to ensure sufficient backup energy or to recalibrate battery accuracy.

**Solution:** If you prefer Home Assistant to take full control of the charging and discharging strategies without any automatic system intervention, please go to the Anker App and manually disable "Backup Reserve (SOC)", "SOC Calibration", "Fast Charging", and "Storm Guard".

**Q: Why might some device combinations not function properly when Home Assistant is used in offline mode?**

A: The Home Assistant offline-mode fix requires firmware support for offline operation across all devices within the system. If only part of a device combination supports offline mode while other devices do not yet, Home Assistant may behave unexpectedly in offline scenarios for that setup.

This is because the offline-mode fix relies on consistent local control and coordination logic across all devices in the system. Support on one device alone does not mean the entire setup is fully ready for offline operation. As firmware development and release timelines differ by product, support may become available earlier for Max AC, 4 E5000 Pro, and Power Dock, while Solarbank E1600 and E2700 support may follow later. We are working to complete offline-mode optimization across the full product lineup as quickly as possible.

**Q: Why is there a discrepancy between the battery's reported charge/discharge energy and the actual AC (grid/home load) energy?**

A: This is a normal physical phenomenon. While theoretical energy is often roughly estimated as "AC power × time," the battery management system (BMS) records the actual physical energy transferred. The discrepancy is primarily caused by AC/DC conversion losses, device standby consumption, and sampling errors (note: standby consumption stacks up when multiple devices are connected in parallel).

This fixed operational overhead exists during both charging and discharging. The lower the operating power, the higher the proportion of this fixed overhead, making the deviation more noticeable. Therefore, during energy transfer:

- When discharging: The actual energy drawn from the battery will exceed the AC output.
- When charging: The AC grid must supply more energy to achieve the battery's actual charged amount.

**Q: How do I add a Power Dock to Home Assistant?**

A: Adding a Power Dock to HA is straightforward — follow these steps:

1. **Update the firmware**: Make sure your Power Dock firmware is updated to the latest version.
2. **Get the IP and add it to HA**: In the Anker App, go to the Power Dock's "Home Setup" page and enable Modbus TCP. Copy the IP address shown on that page and enter it in the integration's configuration in Home Assistant to complete the setup.
3. **Devices that join HA together with the Power Dock**: The Power Dock acts as the central gateway of the whole system, and the devices paired with it are synced to HA as one system.

   Main devices supported for system sync: Solarbank 4, Max, Max AC (can be added together once they form a system with the Power Dock).

   Devices that do not support HA on their own, but can be added through the Power Dock as a proxy:
   - Anker SOLIX Solarbank E1600
   - Anker SOLIX Solarbank 2 E1600 Pro / Plus / AC
   - Anker SOLIX Solarbank 3 E2700 Pro

For more instructions on using Home Assistant and FAQs, please visit: https://anker-webview-eu.anker.com/home-assistant

## Data Security

- **Local communication** — All device control and data reading are performed over local LAN connections. No dependency on cloud servers. Data is transmitted directly between your local Home Assistant instance and the device.
- **Standard protocol** — Uses the Modbus TCP standard protocol for communication.
- **Access control** — Modbus access can be enabled or disabled at any time through the Communication Settings toggle in the Anker App. When disabled, no external platform can access the device via Modbus.

## Troubleshooting

### Connection Issues

**Cannot discover the device:**
- Confirm the device and Home Assistant are on the same LAN
- Confirm the Modbus TCP toggle is enabled in the Anker App
- Verify the device IP address is correct (it may have changed)
- Try pinging the device IP to test network connectivity
- Check if the router firewall is blocking port 502

**Connection drops frequently:**
- Check if the device's Wi-Fi connection is stable
- Confirm the router is working properly
- Set a static IP or DHCP reservation for the device
- Check if the Wi-Fi signal strength is sufficient
- Confirm the device firmware is up to date

### Data Issues

**Sensor data not updating:**
- Check if the network connection is normal
- Confirm the Modbus TCP toggle is enabled in the Anker App
- Restart the Home Assistant integration
- Check if the device has entered standby mode
- Check the Home Assistant logs for communication errors

## Contributing

Contributions are welcome. Please open an [issue](https://github.com/anker-charging/ha-anker-solix-official/issues) to report bugs or suggest features, or submit a pull request.

## License

MIT License — see [LICENSE](LICENSE) for details.
