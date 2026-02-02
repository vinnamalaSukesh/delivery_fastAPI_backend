import os
import random
import secrets
from dotenv import load_dotenv

from fastapi import FastAPI, HTTPException, status
from pydantic import BaseModel
from redis.asyncio import Redis
from twilio.rest import Client
from twilio.base.exceptions import TwilioRestException
from ..config import settings

twilio_client = Client(settings.twilio_account_sid, settings.twilio_auth_token)

def generate_otp(length=6) -> str:
    return "".join([str(secrets.randbelow(10)) for _ in range(length)])

async def send_sms(to_number: str, body: str):
    try:
        message = twilio_client.messages.create(
            body=body,
            from_=settings.twilio_phone_number,
            to=f"+91{to_number}"
        )
        return message.sid
    except TwilioRestException as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, 
            detail=f"Failed to send SMS: {str(e)}"
        )

