# Train ticket assistant demo FAQ

## Demo provider
Train times, prices, and booking references in this project are fictional sample data. The demo provider does not check live railway availability and does not create real reservations.

## Searching for trains
Ask for a route and date using this format: "Find trains from Delhi to Mumbai on 2026-12-20 for 1 passenger". Dates must use YYYY-MM-DD. Passenger count is optional and defaults to one.

## Selecting a train
After the search results appear, select an item with "book option 1", replacing 1 with the option number you want. The selected train and fare are shown before confirmation.

## Booking confirmation
The graph pauses before calling the provider booking method. Type CONFIRM to continue or CANCEL to stop. A confirmed booking from the current mock provider returns a fictional DEMO reference only.

## Real ticket platform
This demo does not connect to a real ticket platform. Live availability, fares, seat selection, passenger details, payment, cancellation, and refunds depend on the platform API and are not documented here.
