# Railway Ticket Reservation API

## Description

This is a RESTful API built with FastAPI that manages railway ticket reservations. It provides functionality for:

- Booking a ticket
- Canceling a ticket
- Viewing booked tickets (including passenger details & summary)
- Viewing available tickets (including unoccupied details & summary)

### Constraints

- 63 confirmed berths total.
- 9 RAC berths that can hold 18 RAC tickets (2 passengers per side-lower berth).
- 10 waiting-list tickets maximum.
- If the waiting-list is full, the system must respond with "No tickets available".
- Children under age 5 do not get a berth but their details must still be stored.
- Priority for lower berths:
  - Passengers aged 60+.
  - Ladies with children, if a lower berth is still available.
- RAC passengers are allocated side-lower berths.

## Tech Stack

- **Backend:** Python, FastAPI
- **Database:** PostgreSQL
- **Containerization:** Docker

## Installation

### Prerequisites

- Docker & Docker Compose installed on your machine.

### Steps

1. Clone the repository:
   ```sh

   cd railway-ticket-reservation-api
   ```
2. Start the services using Docker Compose:
   ```sh
   docker-compose up --build
   ```
3. The API will be available at:
   ```
   http://localhost:8000
   ```

## API Endpoints

### Book a Ticket

- **Endpoint:** `POST http://localhost:8000/api/v1/tickets/book`
- **Request Body:**
  ```json
  {"passengers": [{"name": "John Doe", "age": 69, "gender": "M"}]}
  ```
- **Response:** Returns ticket booking details or an error message if no tickets are available.

### View Booked Tickets

- **Endpoint:** `GET http://localhost:8000/api/v1/tickets/booked`
- **Response:** Returns details of all booked tickets.

### View Available Tickets

- **Endpoint:** `GET http://localhost:8000/api/v1/tickets/available`
- **Response:** Returns details of all available tickets.

### Cancel a Ticket

- **Endpoint:** `POST http://localhost:8000/api/v1/tickets/cancel/{ticket_id}`
- **Example:**
  ```sh
  curl -X POST http://localhost:8000/api/v1/tickets/cancel/1
  ```
- **Response:** Ticket cancellation confirmation or error if the ticket does not exist.

## Running the API

- Use **Postman** to test API requests.
- Ensure the API is running on `http://localhost:8000`.

## Deployment

Currently, the API is designed to run locally.

