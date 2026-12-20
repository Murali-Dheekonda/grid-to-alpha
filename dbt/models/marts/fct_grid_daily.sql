SELECT *
FROM {{ ref('int_grid_daily') }}
ORDER BY respondent, grid_date
