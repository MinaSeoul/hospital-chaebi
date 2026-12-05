from datetime import date as CalendarDate
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ScheduleCandidate(BaseModel):
    model_config = ConfigDict(extra='forbid')
    key: str = Field(min_length=1, max_length=160)
    title: str = Field(max_length=160)
    hospital: str | None = Field(default=None, max_length=100)
    exam_name: str | None = Field(default=None, max_length=160)
    department: str | None = Field(default=None, max_length=160)
    identity_confirmed: bool | None = None
    # Schedule kind; older clients omit it and the server infers it from the name.
    category: Literal['clinic', 'exam', 'surgery', 'admission', 'unknown'] | None = None
    date: CalendarDate | None = None
    time: str | None = Field(default=None, pattern=r'^(?:[01]\d|2[0-3]):[0-5]\d$')
    confirmed: bool = False
    revision: str = Field(min_length=1, max_length=1200)


class LinkRequest(BaseModel):
    model_config = ConfigDict(extra='forbid')
    today: CalendarDate
    candidates: list[ScheduleCandidate] = Field(default_factory=list, max_length=200)
    excluded_keys: list[str] = Field(default_factory=list, max_length=200)

    @field_validator('candidates')
    @classmethod
    def unique_keys(cls, values):
        if len({value.key for value in values}) != len(values):
            raise ValueError('Duplicate schedule key')
        return values


class LinkTarget(BaseModel):
    key: str
    revision: str


class LinkDecision(BaseModel):
    instruction_id: str
    status: Literal['automatic', 'confirm', 'unresolved', 'unchanged', 'not_applicable']
    targets: list[LinkTarget] = Field(default_factory=list)
    target_key: str | None = None
    target_revision: str | None = None
    candidate_keys: list[str] = Field(default_factory=list)
    evidence_ids: list[str] = Field(default_factory=list)
    reason: str
    # Which kind of visit the guide is for, and recommended schedules best first.
    event_category: str = 'unknown'
    ranked_keys: list[str] = Field(default_factory=list)
    source_ids: list[str] = Field(default_factory=list)
    care_phase: Literal['before', 'after', 'visit', 'unspecified'] = 'unspecified'


class LinkResponse(BaseModel):
    plan_id: str
    fingerprint: str
    decisions: list[LinkDecision]
    usage: dict[str, int] = Field(default_factory=dict)
