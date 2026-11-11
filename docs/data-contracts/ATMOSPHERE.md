# Atmospheric analytics

The twenty original CAMS variables remain supported, including surface/model
temperature, dew point, specific humidity, pressure and wind components. Provider
weather remains native evidence where units are unverified.

Wind derivation requires coincident earth-relative eastward u10 and northward
v10 in m/s; `uvRelativeToGrid=0` is captured from GRIB. Missing/rotated/unverified
vectors stay unavailable. Speed is hypot(u,v); meteorological direction is
atan2(-u,-v) clockwise from north. Calm direction is NULL. Spatial weights apply
to components before deriving a province vector. Period products use means of
paired component samples; angles are never averaged arithmetically. The result
is speed/direction of the mean vector, not mean scalar speed.

[ECMWF wind convention](https://confluence.ecmwf.int/pages/viewpage.action?pageId=242074496).
Instantaneous native samples and their period means do not become certified
hourly interval means. Existing publications are not silently enriched: missing
orientation metadata requires bounded source replay before wind is available.
