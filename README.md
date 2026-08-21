# pfdparser

This is a Python package for extracting public financial disclosure data.

## Usage

Place the PDFs you want to extract in a directory, for example, `data/` then run the following command:

```bash
uv run cli.py data/ data/
```

The extracted CSVs will be placed in subdictories of the `data/` directory.
