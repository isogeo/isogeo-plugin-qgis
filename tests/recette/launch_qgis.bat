@echo off
rem Blocking variant of %QGIS_ROOT%\bin\qgis[-ltr].bat (no "start", GRASS skipped) so the caller can wait for QGIS to exit.
rem QGIS 3 LTR bundle: apps\qgis-ltr + Qt5; QGIS 4 bundle: apps\qgis + Qt6 (bin\qt6_env.bat).
call "%QGIS_ROOT%\bin\o4w_env.bat"
set QGIS_APP=qgis-ltr
if not exist "%OSGEO4W_ROOT%\apps\qgis-ltr" set QGIS_APP=qgis
set QT_APP=qt5
if exist "%QGIS_ROOT%\bin\qt6_env.bat" (
    call "%QGIS_ROOT%\bin\qt6_env.bat"
    set QT_APP=qt6
)
path %OSGEO4W_ROOT%\apps\%QGIS_APP%\bin;%PATH%
set QGIS_PREFIX_PATH=%OSGEO4W_ROOT:\=/%/apps/%QGIS_APP%
set GDAL_FILENAME_IS_UTF8=YES
set VSI_CACHE=TRUE
set VSI_CACHE_SIZE=1000000
set QT_PLUGIN_PATH=%OSGEO4W_ROOT%\apps\%QGIS_APP%\qtplugins;%OSGEO4W_ROOT%\apps\%QT_APP%\plugins
"%OSGEO4W_ROOT%\bin\%QGIS_APP%-bin.exe" %*
