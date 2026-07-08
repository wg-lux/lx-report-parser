from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class ReportBaseModel(BaseModel):
    model_config = ConfigDict(extra="ignore", populate_by_name=True)


ConceptKind = Literal[
    "examination_type",
    "finding_type",
    "classification",
    "classification_type",
    "classification_choice",
    "requirement",
    "intervention_type",
]

ClassificationTypeName = Literal[
    "location",
    "morphology",
    "structure",
    "laboratory",
    "laboratory_reference",
    "other",
    "unknown",
]

ChoiceValueKind = Literal[
    "nominal",
    "ordinal",
    "binary",
    "numeric",
    "text",
    "unknown",
]

RequirementStatus = Literal[
    "met",
    "not_met",
    "unknown",
    "not_applicable",
]

ConductedStatus = Literal[
    "conducted",
    "documented",
    "planned",
    "not_conducted",
    "unclear",
]


class EvidenceSpan(ReportBaseModel):
    text: str = Field(description="Short quote or paraphrase grounding the value.")
    section: str | None = Field(
        default=None, description="Source report section if known."
    )
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class TerminologyConcept(ReportBaseModel):
    kind: ConceptKind
    name: str
    code: str | None = None
    description: str | None = None
    source: str | None = Field(
        default=None,
        description="Terminology source, knowledge base, or STANDARD.md concept label.",
    )


class ClassificationChoiceInstance(ReportBaseModel):
    label: str | None = Field(
        default=None,
        description="Human-readable selected classification choice.",
    )
    value: str | float | bool | None = None
    value_kind: ChoiceValueKind = "unknown"
    terminology: TerminologyConcept | None = None
    evidence: list[EvidenceSpan] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class ClassificationInstance(ReportBaseModel):
    name: str
    classification_type: ClassificationTypeName = "unknown"
    choices: list[ClassificationChoiceInstance] = Field(default_factory=list)
    free_text: str | None = None
    complete: bool | None = Field(
        default=None,
        description="Whether the report contains enough data for this classification.",
    )
    terminology: TerminologyConcept | None = None
    evidence: list[EvidenceSpan] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class RequirementEvaluation(ReportBaseModel):
    name: str | None = None
    rule: str | None = Field(
        default=None,
        description="Formal or natural-language prerequisite/documentation rule.",
    )
    status: RequirementStatus = "unknown"
    applies_to: str | None = None
    terminology: TerminologyConcept | None = None
    evidence: list[EvidenceSpan] = Field(default_factory=list)


class InterventionInstance(ReportBaseModel):
    name: str
    intervention_type: str | None = None
    performed: bool | None = None
    target_finding: str | None = None
    caused_follow_up_findings: list[str] = Field(default_factory=list)
    documentation_requirements: list[RequirementEvaluation] = Field(
        default_factory=list
    )
    terminology: TerminologyConcept | None = None
    evidence: list[EvidenceSpan] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class FindingInstance(ReportBaseModel):
    name: str
    finding_type: str | None = None
    present: bool | None = Field(
        default=None,
        description="True for present findings, false for explicitly absent findings.",
    )
    classifications: list[ClassificationInstance] = Field(default_factory=list)
    requirements: list[RequirementEvaluation] = Field(default_factory=list)
    interventions: list[InterventionInstance] = Field(default_factory=list)
    terminology: TerminologyConcept | None = None
    evidence: list[EvidenceSpan] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class ExaminationInstance(ReportBaseModel):
    name: str
    examination_type: str | None = None
    performed: bool | None = None
    indications: list[str] = Field(default_factory=list)
    findings: list[FindingInstance] = Field(default_factory=list)
    requirements: list[RequirementEvaluation] = Field(default_factory=list)
    terminology: TerminologyConcept | None = None
    evidence: list[EvidenceSpan] = Field(default_factory=list)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)


class ConductedThing(ReportBaseModel):
    action_type: Literal[
        "examination",
        "intervention",
        "finding_documentation",
        "classification_documentation",
        "other",
    ]
    name: str
    status: ConductedStatus = "documented"
    evidence: list[EvidenceSpan] = Field(default_factory=list)


class ConductedThingsSummary(ReportBaseModel):
    narrative: str = Field(
        default="",
        description="Concise summary of what was conducted and documented.",
    )
    conducted: list[ConductedThing] = Field(default_factory=list)
    examination_names: list[str] = Field(default_factory=list)
    intervention_names: list[str] = Field(default_factory=list)
    salient_findings: list[str] = Field(default_factory=list)
    open_questions: list[str] = Field(default_factory=list)


class LLMMetadata(ReportBaseModel):
    provider: str | None = None
    model: str | None = None
    endpoint: str | None = None
    response_id: str | None = None
    prompt_tokens: int | None = None
    completion_tokens: int | None = None
    total_tokens: int | None = None
    raw_usage: dict[str, Any] | None = None


class ReportSummaryTableRow(ReportBaseModel):
    report_name: str
    summarized_contents: str


class ReportSummaryTable(ReportBaseModel):
    columns: list[str] = Field(
        default_factory=lambda: ["report_name", "summarized_contents"]
    )
    rows: list[ReportSummaryTableRow] = Field(default_factory=list)

    @classmethod
    def from_results(
        cls, results: list["ReportParseResult"], *, default_report_name: str = "report"
    ) -> "ReportSummaryTable":
        return cls(
            rows=[
                result.to_summary_table_row(default_report_name=default_report_name)
                for result in results
            ]
        )


class ReportParseResult(ReportBaseModel):
    standard_version: str = "STANDARD.md"
    report_name: str | None = Field(
        default=None,
        description="Source report name, filename, or caller-provided identifier.",
    )
    summary: ConductedThingsSummary = Field(default_factory=ConductedThingsSummary)
    examinations: list[ExaminationInstance] = Field(default_factory=list)
    unassigned_findings: list[FindingInstance] = Field(default_factory=list)
    requirements: list[RequirementEvaluation] = Field(default_factory=list)
    interventions: list[InterventionInstance] = Field(default_factory=list)
    terminology_concepts: list[TerminologyConcept] = Field(default_factory=list)
    source_sections: dict[str, str] = Field(default_factory=dict)
    llm: LLMMetadata = Field(default_factory=LLMMetadata)

    def to_summary_table_row(
        self, *, default_report_name: str = "report"
    ) -> ReportSummaryTableRow:
        return ReportSummaryTableRow(
            report_name=self.report_name or default_report_name,
            summarized_contents=self.summary.narrative,
        )
