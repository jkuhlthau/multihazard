10/01/2026

gNATSGO DESCRIPTION
-------------------------
>The gridded National Soil Survey Geographic Database (gNATSGO) is a USDA NRCS SPSD composite database that provides complete 
coverage soils information for all areas of the United States and its Territories. 
>It was created by combining data from the Soil Survey Geographic (SSURGO) database, State Soil Geographic (STATSGO2) database, 
and Raster Soil Survey (RSS) databases into a single, seamless GeoPackage database.
>Read more about gNATSGO at https://www.nrcs.usda.gov/resources/data-and-reports/gridded-national-soil-survey-geographic-database-gnatsgo



ANNUAL RELEASE OF gNATSGO
-------------------------
> A new version of gNATSGO is released each year, usually in January, although timing may vary.
> Updating incorporates all changes and additions to SSURGO and Raster Soil Surveys.
> It also includes refreshing data such as ecological sites and interpretations.



SSURGO PORTAL
-------------
> This database is designed for use with the new SSURGO Portal application and its Soil Data Viewer (SDV) tool, which 
  provides the same ratings as Web Soil Survey.
-- Access SSURGO Portal at: https://www.nrcs.usda.gov/resources/data-and-reports/ssurgo-portal
-- Refer to the Quick Start Guide for installation instructions.
-- Once installed, you can use SDV to create thematic maps for the entire United States. For detailed instructions, see the 
   SSURGO Portal User Guide.
-- You can also watch this YouTube video (starting at the 6-minute mark): https://www.youtube.com/watch?v=4FGuxqxbCG0
-- SDV replaces the old Soil Data Viewer ArcMap tool and the gSSURGO Create Soil Map ArcMap tool.


SOIL DATA VIEWER (SDV)
-----------------------
> A SQLite SSURGO database analysis feature that only exists in the SSURGO Portal application.
-- Creates map-unit-level tables of soil properties, soil interpretations, soil taxonomy, and ecological classes.
> Simplifies access to soil information.
-- SSURGO is complex, making it challenging to derive meaningful information through custom queries.
-- SDV contains a hidden aggregation engine that overcomes this complexity by allowing users to select a rating, enter 
   a few choices, and generate a table.
> Automatically adds a new table with the results to your SQLite SSURGO database.
-- This new table can be joined with the mupolygon or muraster GeoTIFF in GIS, making it easy to visualize and interpret your data.


DB BROWSER
----------
> DB Browser is a free application for viewing and querying SQLite files.
> Since GeoPackages are SQLite files, the gNATSGO database can be opened with DB Browser.


RASTER DATA
-----------
> Soil map unit rasters are delivered as 30m cell-size TIFF files, with DBF attribute tables, statistics, and pyramids pre-built.
-- These files are located outside the GeoPackage and start with muraster....
-- They can be joined to tabular data within the GeoPackage using the mukey column.
-- Raster files are available for the Contiguous United States (CONUS), Alaska, Hawaii, and other island jurisdictions.
-- Multiple rasters were created to minimize file size and support different coordinate systems.
> In 2026, a new set of rasters was created and delivered in the Soil Survey Area Boundaries and Data Source folder.
-- These include soil survey boundaries and a source column, which indicates whether the soil data was derived from 
   Raster Soil Survey (RSS), SSURGO, or STATSGO.


VECTOR DATA
-----------
> The following vector data feature classes are included in the database: mupolygon, mupoint, muline, 
  featpoint, featline, featdesc, and sapolygon.
> All are empty except sapolygon, which was retained to meet database schema requirements.


NEED HELP?
----------
Contact soilshotline@usda.gov for assistance.
