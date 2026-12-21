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
