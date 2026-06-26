# Security And Privacy

This project is designed for local inspection of sensitive records, but it cannot make private data public-safe by itself.

## Local-Only Properties

- The generated viewer uses no external CDN.
- The generated viewer uses no cloud API.
- The generated viewer uses no telemetry.
- The generated viewer does not require Docker.
- The generated viewer can be opened directly from a local file.

## Main Risk

The generated HTML embeds the input records. If the input contains private data, the HTML contains private data too.

Do not publish generated HTML built from private records.

## Privacy Scanner

Run the scanner before publishing samples or generated files:

```powershell
python .\tools\privacy_scan.py .\examples .\docs .\README.md
```

You can add project-specific deny terms:

```powershell
python .\tools\privacy_scan.py .\local-data --deny-pattern "private-code-name" --deny-pattern "internal-host"
```

The scanner checks for common leak patterns such as:

- private key headers
- API key-like strings
- access token-like strings
- Windows user paths
- Unix home paths
- email addresses
- explicitly denied terms

This scanner is a guardrail, not a guarantee. Use code review before publishing.
