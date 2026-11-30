@echo off
rem Blocking variant of %QGIS_ROOT%\bin\qgis-ltr.bat (no "start", GRASS skipped) so the caller can wait for QGIS to exit.
call "%QGIS_ROOT%\bin\o4w_env.bat"
path %OSGEO4W_ROOT%\apps\qgis-ltr\bin;%PATH%
set QGIS_PREFIX_PATH=%OSGEO4W_ROOT:\=/%/apps/qgis-ltr
set GDAL_FILENAME_IS_UTF8=YES
set VSI_CACHE=TRUE
set VSI_CACHE_SIZE=1000000
set QT_PLUGIN_PATH=%OSGEO4W_ROOT%\apps\qgis-ltr\qtplugins;%OSGEO4W_ROOT%\apps\qt5\plugins
"%OSGEO4W_ROOT%\bin\qgis-ltr-bin.exe" %*
