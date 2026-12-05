from pydantic import BaseModel, ConfigDict, field_validator


class ContractModel(BaseModel):
    model_config = ConfigDict(strict=True)


class ExtractionMeta(ContractModel):
    confidence: int | float | None
    status: str
    evidence_ids: list[str]
    needs_review: bool
    review_reason: str | None


class Candidate(ContractModel):
    """서로 다르게 읽히는 값 후보 (v1.1 제안: 선택 필드라 v1.0 앱은 무시한다)."""
    value: str | None
    raw_text: str | None
    mark: str  # printed / handwritten / checkbox / crossed_out / unknown
    evidence_ids: list[str]


class Field(ExtractionMeta):
    value: str | None
    candidates: list[Candidate] | None = None


class EventFields(ContractModel):
    date: Field | None = None
    department: Field | None = None
    exam_name: Field | None = None
    location: Field | None = None

    @field_validator('date', 'department', 'exam_name', 'location')
    @classmethod
    def reject_explicit_null(cls, value: Field | None) -> Field:
        # TypeScript의 선택 필드는 생략할 수 있지만 null 객체는 허용하지 않는다.
        if value is None:
            raise ValueError('Omit an unavailable field instead of setting it to null')
        return value


class EventTime(ExtractionMeta):
    kind: str
    start: str | None
    end: str | None
    candidates: list[Candidate] | None = None


class VisitEvent(ContractModel):
    event_id: str
    kind: str
    fields: EventFields
    times: list[EventTime]


class InstructionTiming(ContractModel):
    event_id: str
    time_kind: str
    reference: str
    offset_minutes: int | float


class InstructionReview(ContractModel):
    content: str | None
    linking: str | None


class Instruction(ExtractionMeta):
    instruction_id: str
    category: str
    text: str
    applies_to: list[str] | None
    condition: str | None
    timing: InstructionTiming | None
    review_details: InstructionReview | None = None


class Contact(ExtractionMeta):
    label: str
    value: str


class Evidence(ContractModel):
    id: str
    page: int | float
    text: str
    bbox: tuple[int | float, int | float, int | float, int | float] | None
    source: str


class DocumentPage(ContractModel):
    number: int | float
    masked_image_id: str


class DocumentInfo(ContractModel):
    doc_type: str
    source_type: str
    hospital: str | None
    title: str | None = None
    pages: list[DocumentPage]
    completeness: str
    group_id: str | None


class PlanRetention(ContractModel):
    policy: str
    basis: str
    anchor_date: str | None
    expires_at: str


class VisitPlan(ContractModel):
    schema_version: str
    document_id: str
    document: DocumentInfo
    events: list[VisitEvent]
    instructions: list[Instruction]
    contacts: list[Contact]
    evidence: list[Evidence]
    retention: PlanRetention | None = None


class ApiError(ContractModel):
    error_code: str
    message: str
    detail: object | None = None
