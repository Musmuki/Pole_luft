# Archive of DWD health forecasts

`dwd/<year>/<date>_<name>.json`: one unchanged copy per day of the public files at
https://opendata.dwd.de/climate_environment/health/alerts/ , saved around 11:20 German time.

| name | file | content |
|---|---|---|
| pollen | s31fg.json | Pollenflug-Gefahrenindex, 8 pollen types, 27 regions, today/tomorrow/day after |
| biowetter | biowetter.json | Biowetter, 11 zones, effects on well-being, circulation, rheumatism, asthma, sleep, headache |
| gt | gt.json | Thermischer Gefahrenindex (felt temperature, heat or cold stress), selected cities, several times a day |
| uvi | uvi.json | UV-Gefahrenindex, daily maximum, selected cities |

Started 2026-12-21. DWD publishes only today plus two days and offers no public history; this archive exists so
these forecasts can later be compared with other data. Region and zone boundaries: `data/dwd_Pollenfluggebiete.geojson`
and `data/dwd_Biowettergebiete.geojson` (DWD GeoServer).

Source: Deutscher Wetterdienst (DWD), licensed CC BY 4.0. The files are unchanged copies.

## Measured air quality (Umweltbundesamt)

`uba/<year>/<date>.csv`: one row per station and day: `pm10`, `pm25` (official daily means), `no2_mean` (mean of the
hourly values, written only with at least 18 hours, `no2_hours` = hours measured), `o3_max8h` (highest 8-hour running
mean of the day, same rule, `o3_hours`), all µg/m³. `uba/stations.csv`: all stations with position, setting and type
(Verkehr = busy road, Hintergrund = background, Industrie). Saved daily for the previous day; filled back to 2025-08-07.
UBA values of the current year are preliminary and can be corrected later.

Source: Umweltbundesamt, https://luftdaten.umweltbundesamt.de , Datenlizenz Deutschland – Namensnennung – Version 2.0.
