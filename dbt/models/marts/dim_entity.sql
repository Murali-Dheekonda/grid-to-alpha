SELECT * FROM (
    VALUES
        ('SMH',   'VanEck Semiconductor ETF',          'semi_etf',     false, false, NULL::INTEGER),
        ('SOXX',  'iShares Semiconductor ETF',         'semi_etf',     false, false, NULL::INTEGER),
        ('SOXQ',  'Invesco PHLX Semiconductor ETF',    'semi_etf',     false, false, NULL::INTEGER),
        ('XSD',   'SPDR S&P Semiconductor ETF (EW)',   'semi_etf',     false, false, NULL::INTEGER),
        ('AIQ',   'Global X AI & Technology ETF',      'ai_etf',       false, false, NULL::INTEGER),
        ('BOTZ',  'Global X Robotics & AI ETF',        'ai_etf',       false, false, NULL::INTEGER),
        ('SPY',   'SPDR S&P 500 ETF Trust',            'benchmark',    false, true,  NULL::INTEGER),
        ('NVDA',  'NVIDIA Corporation',                'chipmaker',    false, false, 1),
        ('TSM',   'Taiwan Semiconductor Mfg',          'chipmaker',    false, false, 12),
        ('AVGO',  'Broadcom Inc.',                     'chipmaker',    false, false, 10),
        ('AMD',   'Advanced Micro Devices',            'chipmaker',    false, false, 12),
        ('MSFT',  'Microsoft Corporation',             'hyperscaler',  true,  false, 6),
        ('AMZN',  'Amazon.com Inc.',                   'hyperscaler',  true,  false, 12),
        ('GOOGL', 'Alphabet Inc.',                     'hyperscaler',  true,  false, 12),
        ('META',  'Meta Platforms Inc.',               'hyperscaler',  true,  false, 12),
        ('ORCL',  'Oracle Corporation',                'hyperscaler',  true,  false, 5)
) AS t(ticker, entity_name, asset_class, is_hyperscaler, is_benchmark, fiscal_year_end_month)
