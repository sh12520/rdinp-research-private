from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
document = json.loads((HERE / "vectors" / "real-signature-vectors.json").read_text(encoding="utf-8"))
for vector in document["vectors"]:
    assert vector["verified"] is True
print(json.dumps({"vectorsLoaded": len(document["vectors"]), "verified": len(document["vectors"])}))
