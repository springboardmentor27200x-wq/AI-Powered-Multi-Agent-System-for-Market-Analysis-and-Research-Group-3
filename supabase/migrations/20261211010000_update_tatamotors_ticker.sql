-- Update delisted TATAMOTORS.NS ticker after demerger to TMPV.NS
UPDATE public.ticker_map
SET company_name = 'Tata Motors Passenger Vehicles Limited',
    yfinance_symbol = 'TMPV.NS'
WHERE ticker_symbol = 'TATAMOTORS';

INSERT INTO public.ticker_map (company_name, ticker_symbol, yfinance_symbol, exchange, sector, is_active)
VALUES ('Tata Motors Passenger Vehicles Limited', 'TMPV', 'TMPV.NS', 'NSE', 'Automobile', TRUE)
ON CONFLICT (ticker_symbol) DO NOTHING;
