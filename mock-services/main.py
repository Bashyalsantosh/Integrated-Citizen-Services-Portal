from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="Mock Government Services (DEMO ONLY)")

# केवल काल्पनिक (Synthetic) डाटा, वास्तविक नागरिकको विवरण होइन।
SYNTHETIC_NID = {
    "MOCK-NID-0001": {"full_name": "Namuna Nagarik Ek", "dob_ad": "1993-04-28", "district": "Kathmandu"},
    "MOCK-NID-0002": {"full_name": "Namuna Nagarik Dui", "dob_ad": "1988-11-02", "district": "Lalitpur"},
}


class NidRequest(BaseModel):
    nid: str


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "service": "mock-services"}


@app.post("/mock/nid/verify")
def verify_nid(req: NidRequest) -> dict:
    record = SYNTHETIC_NID.get(req.nid)
    return {
        "found": record is not None,
        "data": record,
        "disclaimer": "DEMO ONLY: यो आधिकारिक प्रमाणीकरण होइन।",
    }
