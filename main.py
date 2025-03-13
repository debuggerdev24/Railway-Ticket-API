import utils.clients
import utils.http_session
import utils.transport
import utils.session
from fastapi import FastAPI, HTTPException, Depends
from sqlalchemy import create_engine, Column, Integer, String, Enum, Boolean, ForeignKey
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session, relationship
import os
import enum
from pydantic import BaseModel, Field, validator
from typing import Optional, List

import helpers.date_helper
import helpers.file_helper
import helpers.string_helper
import helpers.validation_helper

# Database setup
DATABASE_URL = os.getenv("DATABASE_URL", "postgresql://user:password@localhost:5432/railway_db")
engine = create_engine(DATABASE_URL)
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Enums
class TicketStatus(enum.Enum):
    CONFIRMED = "confirmed"
    RAC = "rac"
    WAITING = "waiting"

# Models
class Passenger(Base):
    __tablename__ = "passengers"
    id = Column(Integer, primary_key=True, index=True)
    name = Column(String, nullable=False)
    age = Column(Integer, nullable=False)
    gender = Column(String, nullable=False)
    ticket_id = Column(Integer, ForeignKey("tickets.id"), nullable=True)
    ticket = relationship("Ticket", back_populates="passengers")

class Ticket(Base):
    __tablename__ = "tickets"
    id = Column(Integer, primary_key=True, index=True)
    status = Column(Enum(TicketStatus), nullable=False)
    berth_number = Column(Integer, nullable=True)
    is_lower_berth = Column(Boolean, default=False)
    passengers = relationship("Passenger", back_populates="ticket")

class BerthCount(Base):
    __tablename__ = "berth_counts"
    id = Column(Integer, primary_key=True, index=True)
    category = Column(String, unique=True)
    total = Column(Integer, nullable=False)
    available = Column(Integer, nullable=False)

# Create tables
Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)

# FastAPI app
app = FastAPI(
    title="Railway Ticket API",
    description="API for booking and managing railway tickets with berth allocation.",
    version="1.0.0"
)

# Dependency
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

# Pydantic models
class PassengerRequest(BaseModel):
    name: str = Field(..., min_length=1, description="Passenger's full name")
    age: int = Field(..., ge=0, le=150, description="Passenger's age")
    gender: str = Field(..., pattern="^[MF]$", description="Passenger's gender (M or F)")

    @validator("name")
    def name_not_empty(cls, v):
        if not v.strip():
            raise ValueError("Name cannot be empty or whitespace")
        return v

class BookRequest(BaseModel):
    passengers: List[PassengerRequest] = Field(..., min_items=1, max_items=6, description="List of passengers (max 6 per ticket)")

class TicketResponse(BaseModel):
    ticket_id: int
    status: str
    berth_number: Optional[int]
    is_lower_berth: bool
    passengers: List[PassengerRequest]

class AvailabilityResponse(BaseModel):
    confirmed: dict
    rac: dict
    waiting: dict

class BookedTicketResponse(BaseModel):
    ticket_id: int
    status: str
    berth_number: Optional[int]
    is_lower_berth: bool
    passengers: List[PassengerRequest]

# Seed initial data
@app.on_event("startup")
async def seed_data():
    db = SessionLocal()
    if not db.query(BerthCount).first():
        db.add_all([
            BerthCount(category="confirmed", total=63, available=63),
            BerthCount(category="rac", total=18, available=18),
            BerthCount(category="waiting", total=10, available=10)
        ])
        db.commit()
    db.close()

@app.get("/", summary="Root endpoint")
async def root():
    return {"message": "Welcome to the Railway Ticket API"}

@app.post("/api/v1/tickets/book", response_model=TicketResponse, summary="Book a ticket")
async def book_ticket(request: BookRequest, db: Session = Depends(get_db)):
    """Book a ticket with berth allocation based on availability and priority."""
    with db.begin():
        berth_counts = {c.category: c for c in db.query(BerthCount).with_for_update().all()}
        
        has_senior = any(p.age >= 60 for p in request.passengers)
        has_lady_with_child = any(p.gender == "F" and any(p2.age < 5 for p2 in request.passengers) 
                                for p in request.passengers)
        is_lower_berth = has_senior or (has_lady_with_child and berth_counts["confirmed"].available > 0)

        if berth_counts["confirmed"].available > 0:
            status = TicketStatus.CONFIRMED
            berth_number = 63 - berth_counts["confirmed"].available + 1
            berth_counts["confirmed"].available -= 1
        elif berth_counts["rac"].available > 0:
            status = TicketStatus.RAC
            berth_number = 63 + (18 - berth_counts["rac"].available) + 1
            is_lower_berth = True
            berth_counts["rac"].available -= 1
        elif berth_counts["waiting"].available > 0:
            status = TicketStatus.WAITING
            berth_number = None
            is_lower_berth = False
            berth_counts["waiting"].available -= 1
        else:
            raise HTTPException(status_code=400, detail="No tickets available at this time")

        ticket = Ticket(status=status, berth_number=berth_number if status != TicketStatus.WAITING else None, 
                       is_lower_berth=is_lower_berth)
        db.add(ticket)
        db.flush()

        for p in request.passengers:
            passenger = Passenger(name=p.name, age=p.age, gender=p.gender, ticket_id=ticket.id)
            db.add(passenger)

        db.flush()
        ticket_data = {
            "ticket_id": ticket.id, 
            "status": ticket.status.value, 
            "berth_number": ticket.berth_number, 
            "is_lower_berth": ticket.is_lower_berth,
            "passengers": [{"name": p.name, "age": p.age, "gender": p.gender} for p in request.passengers]
        }
        db.commit()
    return ticket_data

@app.post("/api/v1/tickets/cancel/{ticket_id}", summary="Cancel a ticket")
async def cancel_ticket(ticket_id: int, db: Session = Depends(get_db)):
    """Cancel a ticket and promote others if applicable."""
    with db.begin():
        ticket = db.query(Ticket).filter(Ticket.id == ticket_id).first()
        if not ticket:
            raise HTTPException(status_code=404, detail=f"Ticket ID {ticket_id} not found")
        
        berth_counts = {c.category: c for c in db.query(BerthCount).with_for_update().all()}
        
        if ticket.status == TicketStatus.CONFIRMED:
            berth_counts["confirmed"].available += 1
            rac_ticket = db.query(Ticket).filter(Ticket.status == TicketStatus.RAC).order_by(Ticket.id).first()
            if rac_ticket:
                rac_ticket.status = TicketStatus.CONFIRMED
                rac_ticket.berth_number = ticket.berth_number
                rac_ticket.is_lower_berth = ticket.is_lower_berth
                berth_counts["rac"].available += 1
                waiting_ticket = db.query(Ticket).filter(Ticket.status == TicketStatus.WAITING).order_by(Ticket.id).first()
                if waiting_ticket:
                    waiting_ticket.status = TicketStatus.RAC
                    waiting_ticket.berth_number = 63 + (18 - berth_counts["rac"].available)
                    waiting_ticket.is_lower_berth = True
                    berth_counts["waiting"].available += 1
                    berth_counts["rac"].available -= 1
        
        elif ticket.status == TicketStatus.RAC:
            berth_counts["rac"].available += 1
            waiting_ticket = db.query(Ticket).filter(Ticket.status == TicketStatus.WAITING).order_by(Ticket.id).first()
            if waiting_ticket:
                waiting_ticket.status = TicketStatus.RAC
                waiting_ticket.berth_number = ticket.berth_number
                waiting_ticket.is_lower_berth = True
                berth_counts["waiting"].available += 1
                berth_counts["rac"].available -= 1
        
        elif ticket.status == TicketStatus.WAITING:
            berth_counts["waiting"].available += 1
        
        db.delete(ticket)
        db.commit()
        return {"message": f"Ticket {ticket_id} cancelled successfully"}

@app.get("/api/v1/tickets/available", response_model=AvailabilityResponse, summary="Get ticket availability")
async def get_available(db: Session = Depends(get_db)):
    """Retrieve the current availability of confirmed, RAC, and waiting tickets."""
    berth_counts = db.query(BerthCount).all()
    return {c.category: {"total": c.total, "available": c.available} for c in berth_counts}

@app.get("/api/v1/tickets/booked", response_model=List[BookedTicketResponse], summary="Get all booked tickets")
async def get_booked(db: Session = Depends(get_db)):
    """List all booked tickets with passenger details."""
    tickets = db.query(Ticket).all()
    if not tickets:
        return []
    return [{
        "ticket_id": t.id,
        "status": t.status.value,
        "berth_number": t.berth_number,
        "is_lower_berth": t.is_lower_berth,
        "passengers": [{"name": p.name, "age": p.age, "gender": p.gender} for p in t.passengers]
    } for t in tickets]