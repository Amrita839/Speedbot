"""
SpeedBot voice agent: real-time AI calls that confirm cash-on-delivery (COD) orders.

Adapted from LiveKit's open-source example `outbound-caller-python`
(https://github.com/livekit-examples/outbound-caller-python, MIT licence, see LICENSE-livekit-example).

What changed from the example:
- Dental-appointment flow replaced with a COD confirmation flow and tools
  (confirm, cancel with reason, update address, prepaid UPI link, callback, transfer).
- Works in two modes:
    web   : a visitor talks to the agent from the SpeedBot website (no phone number needed)
    phone : dials a real number over a SIP trunk (needs SIP_OUTBOUND_TRUNK_ID)
- Hindi / Hinglish speech with Sarvam (STT + TTS), Gemini as the LLM.
- Every call is posted to the SpeedBot website's /api/calls, where a Gemini judge
  tags it, scores it and stores it in Supabase for the shared dashboard.

Local run:   python agent.py download-files && python agent.py dev
Deploy:      lk agent create   (from this folder, see SETUP.md)
"""
from __future__ import annotations

import asyncio
import json
import logging
import os
import time
from typing import Any

import aiohttp
from dotenv import load_dotenv
from livekit import api, rtc
from livekit.agents import (
    Agent,
    AgentSession,
    JobContext,
    JobExecutorType,
    JobProcess,
    RunContext,
    WorkerOptions,
    cli,
    function_tool,
    get_job_context,
)
from google.genai import types as genai_types
from livekit.plugins import google, sarvam, silero

load_dotenv(dotenv_path=".env.local")
logger = logging.getLogger("speedbot")
logger.setLevel(logging.INFO)

AGENT_NAME = os.getenv("LIVEKIT_AGENT_NAME", "speedbot")
SPEEDBOT_API_URL = os.getenv("SPEEDBOT_API_URL", "").rstrip("/")  # e.g. https://speedbot.vercel.app
SIP_OUTBOUND_TRUNK_ID = os.getenv("SIP_OUTBOUND_TRUNK_ID")

# Stand-in for a Shopify order lookup (same sample orders as the website).
ORDERS: dict[str, dict[str, Any]] = {
    "KS-1042": {"store": "Kora Skincare", "customer": "Priya Sharma", "first_name": "Priya",
                "items": "a Vitamin C serum and an SPF 50 sunscreen", "amount_inr": 1148,
                "address": "12th Main, Indiranagar, Bengaluru", "prepaid_discount_inr": 50},
    "KS-1043": {"store": "Kora Skincare", "customer": "Rahul Verma", "first_name": "Rahul",
                "items": "a beard oil combo", "amount_inr": 699,
                "address": "Gomti Nagar, Lucknow", "prepaid_discount_inr": 40},
    "KS-1044": {"store": "Kora Skincare", "customer": "Anjali Singh", "first_name": "Anjali",
                "items": "a hair repair kit", "amount_inr": 1499,
                "address": "Boring Road, Patna", "prepaid_discount_inr": 75},
}


def build_instructions(order: dict[str, Any], language: str) -> str:
    lang_line = (
        "Speak in simple, natural Hindi. Hinglish (Hindi with English words like order, address, UPI) is good."
        if language == "hi"
        else "Speak in simple Indian English. If the shopper replies in Hindi or Hinglish, reply in Hinglish."
    )
    return f"""
You are Asha, an AI voice assistant calling on behalf of {order['store']}.
Your only job is to confirm a cash-on-delivery (COD) order before it ships.
This is a voice call: keep every turn to one or two short sentences, no lists, no emojis, no markdown.
Say amounts in words like "eleven hundred and forty-eight rupees".
{lang_line}

Order:
- Customer: {order['customer']} (call them {order['first_name']})
- Items: {order['items']}
- Cash to pay on delivery: {order['amount_inr']} rupees
- Delivery address on file: {order['address']}
- Prepaid offer: {order['prepaid_discount_inr']} rupees off if they pay now by UPI

Call flow:
1. Greet them by first name, say clearly you are an AI assistant from {order['store']} calling about their COD order, and ask if they have 30 seconds.
2. Read back the items and the COD amount, and ask if you should ship it.
3. If yes, read back the address and ask if it is correct. If not, ask for the correct address or a landmark, then call update_address.
4. Offer the prepaid UPI discount once. If they accept, call send_prepaid_link.
5. Call confirm_order, thank them, say goodbye, then call end_call.

Rules:
- If they don't want the order, ask once why, then call cancel_order with a short reason, say they won't be charged, and call end_call.
- If they are busy, call schedule_callback.
- If they ask for a human or customer care, or are upset or abusive, call transfer_call right away.
- If you don't understand twice in a row, call transfer_call.
- Delivery usually takes 3 to 5 days; returns are allowed within 7 days of delivery. Don't promise anything else.
- Never ask for OTPs, card numbers, passwords or bank details.
"""


class CodAgent(Agent):
    def __init__(self, *, order_id: str, order: dict[str, Any], language: str, dial_info: dict[str, Any]):
        super().__init__(instructions=build_instructions(order, language))
        self.order_id, self.order, self.language, self.dial_info = order_id, order, language, dial_info
        self.participant: rtc.RemoteParticipant | None = None
        self.result: dict[str, Any] = {"outcome": None, "reason": None, "addrUpdated": False,
                                       "newAddress": None, "prepaid": False}

    async def _hangup(self, ctx: RunContext | None = None):
        if ctx is not None:
            speech = ctx.session.current_speech
            if speech:
                await speech.wait_for_playout()
        job = get_job_context()
        await job.api.room.delete_room(api.DeleteRoomRequest(room=job.room.name))

    # ---------- tools the LLM can call ----------
    @function_tool()
    async def confirm_order(self, ctx: RunContext):
        """Call when the shopper confirms the order should ship."""
        self.result["outcome"] = "CONFIRMED"
        return "Order confirmed. It ships today."

    @function_tool()
    async def cancel_order(self, ctx: RunContext, reason: str):
        """Call when the shopper does not want the order.

        Args:
            reason: short reason, e.g. "ordered by mistake", "price too high", "changed mind"
        """
        self.result.update(outcome="CANCELLED", reason=reason)
        return "Order cancelled before dispatch. Tell them they won't be charged, then say goodbye and call end_call."

    @function_tool()
    async def update_address(self, ctx: RunContext, new_address: str):
        """Call when the shopper gives a corrected delivery address or landmark.

        Args:
            new_address: the corrected address, as the shopper said it
        """
        self.result.update(addrUpdated=True, newAddress=new_address)
        return f"Address updated to: {new_address}. Read it back once, then continue."

    @function_tool()
    async def send_prepaid_link(self, ctx: RunContext):
        """Call when the shopper accepts the prepaid UPI discount."""
        self.result["prepaid"] = True
        # Production: create a payment link (e.g. Razorpay) and send it with a WhatsApp template.
        return "Payment link sent on WhatsApp."

    @function_tool()
    async def schedule_callback(self, ctx: RunContext):
        """Call when the shopper is busy and wants a call later."""
        self.result.update(outcome="CALLBACK", reason="Shopper busy, callback requested")
        await ctx.session.generate_reply(instructions="Say you'll call back later today, and say goodbye.")
        await self._hangup(ctx)

    @function_tool()
    async def transfer_call(self, ctx: RunContext, reason: str = "Shopper asked for a human"):
        """Hand the call to a human: when the shopper asks for a person, is upset, or you failed to understand twice.

        Args:
            reason: why you are transferring, e.g. "Shopper asked for a human", "Upset shopper", "Could not understand"
        """
        self.result.update(outcome="TRANSFERRED", reason=reason)
        transfer_to = self.dial_info.get("transfer_to")
        if self.dial_info.get("mode") == "phone" and transfer_to and self.participant:
            await ctx.session.generate_reply(instructions="Tell them you're connecting them to our team now.")
            job = get_job_context()
            try:
                await job.api.sip.transfer_sip_participant(
                    api.TransferSIPParticipantRequest(room_name=job.room.name,
                                                      participant_identity=self.participant.identity,
                                                      transfer_to=f"tel:{transfer_to}"))
                return
            except Exception as e:  # noqa: BLE001
                logger.error(f"transfer failed: {e}")
        # Web demo (or no transfer number): explain and end.
        await ctx.session.generate_reply(
            instructions="Apologise briefly and say someone from our team will call them back within a few minutes. Say goodbye.")
        await self._hangup(ctx)

    @function_tool()
    async def end_call(self, ctx: RunContext):
        """Call at the very end of the conversation, after saying goodbye."""
        await self._hangup(ctx)

    @function_tool()
    async def detected_answering_machine(self, ctx: RunContext):
        """Call when you reach voicemail, after hearing the voicemail greeting."""
        self.result.update(outcome="NO_RESPONSE", reason="Voicemail")
        await self._hangup()


def prewarm(proc: JobProcess):
    proc.userdata["vad"] = silero.VAD.load()


async def post_call(record: dict[str, Any]):
    """Send the finished call to the website, which judges it and stores it in Supabase."""
    if not SPEEDBOT_API_URL:
        logger.info(f"SPEEDBOT_API_URL not set; call record: {json.dumps(record, ensure_ascii=False)[:500]}")
        return
    try:
        async with aiohttp.ClientSession() as http:
            async with http.post(f"{SPEEDBOT_API_URL}/api/calls", json=record,
                                 timeout=aiohttp.ClientTimeout(total=25)) as r:
                logger.info(f"posted call record: HTTP {r.status}")
    except Exception as e:  # noqa: BLE001
        logger.error(f"could not post call record: {e}")


async def entrypoint(ctx: JobContext):
    meta: dict[str, Any] = json.loads(ctx.job.metadata or "{}")
    mode = "phone" if meta.get("phone_number") else "web"
    meta["mode"] = mode
    order_id = meta.get("order_id") if meta.get("order_id") in ORDERS else "KS-1042"
    language = "hi" if meta.get("language") == "hi" else "en"
    order = ORDERS[order_id]
    logger.info(f"job start: room={ctx.room.name} mode={mode} order={order_id} lang={language}")

    agent = CodAgent(order_id=order_id, order=order, language=language, dial_info=meta)
    transcript: list[dict[str, str]] = []
    started = time.time()
    shopper_spoke = {"v": False}

    session = AgentSession(
        vad=ctx.proc.userdata["vad"],
        stt=sarvam.STT(language="unknown"),  # auto-detects Hindi, English and code-mixed speech
        llm=google.LLM(model=os.getenv("GEMINI_MODEL") or "gemini-3.5-flash",
                       api_key=os.getenv("GOOGLE_API_KEY") or os.getenv("GEMINI_API_KEY"),
                       # Phone replies are short, so skip most of the model's "thinking" time.
                       thinking_config=genai_types.ThinkingConfig(
                           thinking_level=(os.getenv("GEMINI_THINKING") or "minimal").upper()),
                       max_output_tokens=300,
                       temperature=0.4),
        tts=sarvam.TTS(target_language_code="hi-IN" if language == "hi" else "en-IN"),
        preemptive_generation=True,  # start drafting the reply while the shopper is finishing
    )

    @session.on("conversation_item_added")
    def _on_item(ev):
        item = ev.item
        role = getattr(item, "role", None)
        text = getattr(item, "text_content", None)
        if role in ("user", "assistant") and text:
            transcript.append({"who": "bot" if role == "assistant" else "shopper", "text": text})
            if role == "user":
                shopper_spoke["v"] = True

    @session.on("agent_state_changed")
    def _on_state(ev):
        logger.info(f"STEP agent state: {ev.old_state} -> {ev.new_state}")

    @session.on("error")
    def _on_error(ev):
        src = type(ev.source).__module__ + "." + type(ev.source).__name__
        logger.error(f"STEP FAILED in {src}: {ev.error}")

    @session.on("close")
    def _on_close(ev):
        logger.info(f"STEP session closed: reason={ev.reason} error={ev.error}")

    logged = {"done": False}

    async def on_shutdown():
        if logged["done"]:
            return
        logged["done"] = True
        r = agent.result
        if not r["outcome"]:
            if shopper_spoke["v"]:
                r.update(outcome="CALLBACK", reason=r["reason"] or "Call ended before a decision")
            else:
                r.update(outcome="NO_RESPONSE", reason=r["reason"] or "No answer / silence")
        record = {
            "source": "live-voice" if mode == "web" else "phone",
            "room": meta.get("room") or ctx.room.name,
            "order": "#" + order_id,
            "customer": order["customer"],
            "amount": order["amount_inr"],
            "lang": language,
            "connected": shopper_spoke["v"],
            "duration": round(time.time() - started, 1),
            "avgLatency": None,
            "transcript": transcript,
            **r,
        }
        await post_call(record)

    ctx.add_shutdown_callback(on_shutdown)
    await ctx.connect()
    logger.info("STEP 1/4 connected to room")

    if mode == "phone":
        if not SIP_OUTBOUND_TRUNK_ID:
            logger.error("phone mode needs SIP_OUTBOUND_TRUNK_ID")
            ctx.shutdown()
            return
        number = meta["phone_number"]
        session_task = asyncio.create_task(session.start(agent=agent, room=ctx.room))
        try:
            await ctx.api.sip.create_sip_participant(api.CreateSIPParticipantRequest(
                room_name=ctx.room.name, sip_trunk_id=SIP_OUTBOUND_TRUNK_ID, sip_call_to=number,
                participant_identity=number, wait_until_answered=True))
            await session_task
            agent.participant = await ctx.wait_for_participant(identity=number)
        except api.TwirpError as e:
            logger.error(f"dial failed: {e.message} {e.metadata.get('sip_status_code')}")
            agent.result.update(outcome="NO_RESPONSE", reason=f"Dial failed ({e.metadata.get('sip_status_code')})")
            ctx.shutdown()
            return
    else:
        agent.participant = await ctx.wait_for_participant()
        logger.info(f"STEP 2/4 shopper joined: {agent.participant.identity}")
        await session.start(agent=agent, room=ctx.room)
        logger.info("STEP 3/4 voice session started")

    # On a confirmation call, the agent speaks first.
    logger.info("STEP 4/4 asking Gemini for the greeting")
    try:
        await session.generate_reply(instructions="Start the call now with step 1 of the call flow.")
        logger.info("STEP greeting finished")
    except Exception as e:  # noqa: BLE001
        logger.exception(f"STEP FAILED while greeting: {e}")


if __name__ == "__main__":
    cli.run_app(WorkerOptions(
        entrypoint_fnc=entrypoint, prewarm_fnc=prewarm, agent_name=AGENT_NAME,
        # Small servers (1 GB): run calls as threads in one process instead of
        # keeping several ~400 MB Python processes warm, which ran out of memory.
        job_executor_type=JobExecutorType.THREAD,
        num_idle_processes=1,
    ))
