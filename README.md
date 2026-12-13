# Pacific Power

[![GitHub Activity][commits-shield]][commits]
[![License][license-shield]](LICENSE)

[![HACS][hacs-badge]][hacs]
![Project Maintenance][maintenance-shield]

[![Community Forum][forum-shield]][forum]

Home Assistant custom integration for [Pacific Power][pacific-power].

<img src="pacific-power-logo.svg" alt="Pacific Power" width="250">

## Installation

### Option 1: HACS (recommended)

[![Open your Home Assistant instance and open this repository in HACS][hacs-repository-badge]][hacs-repository]

1. Click the button above, or open HACS in Home Assistant.
2. Go to HACS -> Integrations -> three dots menu -> Custom repositories.
3. Add `https://github.com/jasonchuanet/ha-pacific-power` as an Integration.
4. Search for "Pacific Power" and install it.
5. Restart Home Assistant.
6. Continue to Configuration.

### Option 2: Manual installation

1. Download the [main branch ZIP](https://github.com/jasonchuanet/ha-pacific-power/archive/refs/heads/main.zip) or choose **Code → Download ZIP** on GitHub.
2. Extract the archive and copy `custom_components/pacific_power` to your Home
   Assistant `custom_components` directory:

    ```text
    config/
    └── custom_components/
        └── pacific_power/
            ├── __init__.py
            ├── config_flow.py
            ├── manifest.json
            └── ...
    ```

3. Restart Home Assistant.
4. Continue to Configuration.

Manual installs do not receive HACS update notifications.

## Configuration

[![Open your Home Assistant instance and start setting up Pacific Power][config-flow-badge]][config-flow]

The integration currently supports Pacific Power username/password login only.
If multi-factor authentication is enabled on your web profile, disable it from
the **Manage account** page before configuring the integration.

1. Click the button above, or go to Settings -> Devices & services.
2. Click Add Integration and search for "Pacific Power".
3. Enter your Pacific Power username and password.

## Sensors and statistics

The integration exposes sensors for:

- Current bill forecasted cost
- Current bill forecasted cost range
- Current billing-period energy consumption in kWh

It also imports historical energy usage and cost statistics into Home
Assistant's recorder when Pacific Power makes the data available. Pacific Power
may publish usage data a few days after consumption occurs.

Usage normally refreshes the last seven days. After an outage the integration
requests up to 60 days of hourly data and resumes from the saved total. Older
gaps outside that window may remain. The provider does not supply hourly
prices, so the integration imports available daily charges separately from
hourly kWh, with monthly charges for older history on first import. Missing
prices are not treated as free power. Previously imported costs are not
rewritten, including zeroes from older versions.

## Moving from the Rocky Mountain Power integration

Pacific Power installs as the new Home Assistant domain `pacific_power`. Home
Assistant cannot migrate a config entry between integration domains, so remove
the old integration, add Pacific Power, and reselect the new statistics in the
Energy Dashboard if necessary.

## Contributing

See the [contribution guidelines](CONTRIBUTING.md).

---

[commits-shield]: https://img.shields.io/github/commit-activity/y/jasonchuanet/ha-pacific-power.svg?style=for-the-badge
[commits]: https://github.com/jasonchuanet/ha-pacific-power/commits/main
[config-flow-badge]: https://my.home-assistant.io/badges/config_flow_start.svg
[config-flow]: https://my.home-assistant.io/redirect/config_flow_start/?domain=pacific_power
[forum-shield]: https://img.shields.io/badge/community-forum-brightgreen.svg?style=for-the-badge
[forum]: https://community.home-assistant.io/
[hacs]: https://github.com/custom-components/hacs
[hacs-badge]: https://img.shields.io/badge/HACS-Custom-orange.svg?style=for-the-badge
[hacs-repository-badge]: https://my.home-assistant.io/badges/hacs_repository.svg
[hacs-repository]: https://my.home-assistant.io/redirect/hacs_repository/?owner=jasonchuanet&repository=ha-pacific-power&category=integration
[license-shield]: https://img.shields.io/github/license/jasonchuanet/ha-pacific-power.svg?style=for-the-badge
[maintenance-shield]: https://img.shields.io/badge/maintainer-jasonchuanet-blue.svg?style=for-the-badge
[pacific-power]: https://www.pacificpower.net
