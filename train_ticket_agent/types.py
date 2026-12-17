"""Typed state and data records shared by the graph and provider."""

from typing import Literal, TypedDict


class SearchRequest(TypedDict):
    origin: str
    destination: str
    travel_date: str
    passengers: int


class TrainOffer(TypedDict):
    train_number: str
    train_name: str
    origin: str
    destination: str
    travel_date: str
    departure_time: str
    arrival_time: str
    passengers: int
    fare_per_passenger: float
    total_fare: float
    currency: str


class BookingReceipt(TypedDict):
    booking_reference: str
    status: Literal["CONFIRMED"]
    train_number: str
    travel_date: str
    passengers: int
    total_fare: float
    currency: str


class AgentState(TypedDict, total=False):
    user_input: str
    next_step: str
    request: SearchRequest
    search_results: list[TrainOffer]
    selection_index: int
    pending_ticket: TrainOffer | None
    approval_granted: bool
    booking_receipt: BookingReceipt | None
    reply: str


