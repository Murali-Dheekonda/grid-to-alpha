SELECT
    period_ts,
    CAST(period_ts AS DATE) AS grid_date,
    EXTRACT(HOUR FROM period_ts) AS grid_hour,
    UPPER(TRIM(respondent)) AS respondent,
    TRIM(respondent_name) AS respondent_name,
    UPPER(TRIM(fueltype)) AS fueltype,
    TRIM(type_name) AS fuel_name,
    CAST(mwh_value AS DOUBLE) AS mwh_value,
    TRIM(value_units) AS value_units
FROM {{ source('raw', 'raw_grid_hourly') }}
