"""Ticket provider interface and fictional demo implementation."""

from typing import Protocol
from uuid import uuid4

from train_ticket_agent.types import BookingReceipt, SearchRequest, TrainOffer


class TicketPlatform(Protocol):
    """Operations required from a train-ticket platform adapter."""

    @property
    def provider_name(self) -> str: ...

    def search_trains(self, request: SearchRequest) -> list[TrainOffer]: ...

    def book_ticket(self, offer: TrainOffer) -> BookingReceipt: ...


class MockTicketPlatform:
    """Return fictional train options and booking references for local demos."""

    provider_name = "mock demo provider"

    def search_trains(self, request: SearchRequest) -> list[TrainOffer]:
        schedules = [
            ("DEMO-101", "Demo City Express", "06:15", "12:30", 450.0),
            ("DEMO-202", "Demo Intercity", "09:40", "16:05", 620.0),
            ("DEMO-303", "Demo Night Line", "21:10", "05:50", 780.0),
        ]
        offers: list[TrainOffer] = []
        for number, name, departure, arrival, fare in schedules:
            offers.append(
                {
                    "train_number": number,
                    "train_name": name,
                    "origin": request["origin"],
                    "destination": request["destination"],
                    "travel_date": request["travel_date"],
                    "departure_time": departure,
                    "arrival_time": arrival,
                    "passengers": request["passengers"],
                    "fare_per_passenger": fare,
                    "total_fare": fare * request["passengers"],
                    "currency": "DEMO",
                }
            )
        return offers

    def book_ticket(self, offer: TrainOffer) -> BookingReceipt:
        return {
            "booking_reference": f"DEMO-{uuid4().hex[:8].upper()}",
            "status": "CONFIRMED",
            "train_number": offer["train_number"],
            "travel_date": offer["travel_date"],
            "passengers": offer["passengers"],
            "total_fare": offer["total_fare"],
            "currency": offer["currency"],
        }
