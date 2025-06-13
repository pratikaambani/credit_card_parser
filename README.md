# Credit Card Statement Parser

Parse multiple credit card statement PDFs (Indian banks) and export structured transaction data to a single Excel file.

## Setup

```bash
cd credit_card_parser
pip install -r requirements.txt
```

## Usage

```bash
python main.py --input ./statements --output report.xlsx
```

- `--input`, `-i`: Folder containing statement PDFs (default: `./statements`)
- `--output`, `-o`: Output Excel path (default: `report.xlsx`)
- `--verbose`, `-v`: Enable debug logging

## Output

- **Sheet 1 – All Transactions**: Card Name, Statement Month, Transaction Date, Description, Amount, Debit/Credit, Category, Raw Line, Reference, and optional High Value flag.
- **Sheet 2 – Monthly Summary**: Per-statement-month counts and totals (debits, credits, net).
- **Sheet 3 – Category Summary**: Spending by category (debits only).

## Config

- `config/banks.yaml`: Bank display names and detection keywords.
- `config/categories.yaml`: Category rules (description_contains / description_regex), default category, and optional `high_value_threshold`.

## Adding a New Bank

1. Add a new parser in `parser/` extending `BaseParser` (e.g. `sbi_parser.py`).
2. Implement `can_parse(text)`, `get_statement_month(text)`, and optionally override `parse_lines` or regex in config.
3. Call `register_parser(YourParser.bank_code, YourParser)` in the parser module.
4. Import the parser in `main.py` so it is registered at runtime.
5. Optionally add detection keywords in `config/banks.yaml`.

## Supported Banks (parsers)

- **HDFC** (implemented). Others (Amex, AU, AXIS, BoB, CSB, Federal, HSBC, ICICI, IDFC, IndusInd, RBL, SBI, SC, SouthIndian, Yes, Suryoday, DCB, Deutsche) can be added by following the steps above.
