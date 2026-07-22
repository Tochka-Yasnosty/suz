# Medical NER Parser

Open-source extraction core for Russian medical directions.

The package combines Natasha NER with deterministic extractors for patient names, dates, sex, study IDs, modalities, contrast markers, anatomical regions, and anamnesis.

## Install

```bash
pip install -e .
```

## Usage

```python
from medical_parser.api import create_parser

parser = create_parser()
result = parser.parse("Иванов Иван Иванович 01.01.1980 МРТ головного мозга 12345")
print(result["patient_name"], result["study_type"])
```

The commercial report-template corpus and document generation are intentionally excluded. `description` and `conclusion` are returned as `None`; all extraction fields remain available.

## License

MIT (see LICENSE).
