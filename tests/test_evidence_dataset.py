from pathlib import Path
import json
import pytest
from zivra.ai.orchestration import Evidence, Step
from zivra.ai.review import review
from zivra.memory.knowledge import Knowledge

DATA = json.loads((Path(__file__).parent/"fixtures/evidence-v2.json").read_text())


@pytest.mark.parametrize("query,document,quote,supported", DATA["cases"])
def test_retrieval_and_quotation(tmp_path, query, document, quote, supported):
    library = Knowledge(tmp_path)
    for name, content in DATA["documents"].items():
        source = tmp_path/name
        source.write_text(content)
        library.import_file(source)
    hit = library.ranked(None, query)[0]
    assert hit.document == document
    evidence = Evidence(Step("read","Research","knowledge.search","knowledge.read"), hit.text)
    result = review(f'"{quote}" [E1]', [evidence])
    assert ("Direct quote in E1" if supported else "Quote missing from E1") in result
