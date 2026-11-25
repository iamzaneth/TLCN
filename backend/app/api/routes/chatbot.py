from fastapi import APIRouter, Depends, Request, Response
from app.api.auth import current_profile
from app.services.chatbot import ChatRequest

router = APIRouter(prefix='/chatbot', tags=['chatbot'])

@router.post('/chat')
async def chat(body: ChatRequest, request: Request, response: Response, profile=Depends(current_profile)):
    response.headers['Cache-Control'] = 'no-store'
    return await request.app.state.chatbot.reply(body, profile, request.app.state)
