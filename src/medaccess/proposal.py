"""The Proposal the agent puts to the District Pharmacy Manager (strict schema).

The model refers to transport options by the ids the tools returned. It never
retypes dates, lead times or costs: the plan checker re-derives every number.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

ProposalType = Literal["transfer_plan", "escalation", "partial_plus_escalation"]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class TransferItem(_Strict):
    donor: str = Field(description="Facility id of the donor, as returned by find_donors.")
    quantity: int = Field(gt=0, description="Packs to move.")
    tier: Literal["surplus", "borrowing"] = Field(
        description="'surplus' if within the donor's Surplus, 'borrowing' if it goes beyond it."
    )
    uses_short_dated: bool = Field(description="True if short-dated stock is included.")
    short_dated_quantity: int = Field(default=0, ge=0, description="How many of the packs are short-dated.")
    transport_option_id: str = Field(description="Id of a possible option from list_transport_options.")
    backup_option_id: str | None = Field(
        default=None, description="Required when the chosen option's reliability is below the backup threshold."
    )


class RuledOutOption(_Strict):
    option: str = Field(description="The option or donor considered, in plain words or as an option id.")
    reason: str = Field(description="Why it was ruled out, taken from the tool results.")


class EscalationItem(_Strict):
    quantity_requested: int = Field(gt=0, description="Packs requested from beyond the district.")
    options_ruled_out: list[RuledOutOption] = Field(description="Every option considered and why it didn't work.")


class Proposal(_Strict):
    type: ProposalType
    recipient: str = Field(description="Facility id of the clinic that will run short.")
    medicine: str = Field(description="Medicine id.")
    transfers: list[TransferItem] = Field(default_factory=list)
    escalation: EscalationItem | None = None
    rationale: str = Field(description="At most two sentences: why this over the alternatives.")
