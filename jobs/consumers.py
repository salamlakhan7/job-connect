import json
from channels.generic.websocket import AsyncWebsocketConsumer
from channels.db import database_sync_to_async
from django.contrib.auth.models import AnonymousUser
from django.contrib.auth import get_user_model
from .models import ChatRoom, ChatMessage, ChatAttachment

User = get_user_model()


class ChatConsumer(AsyncWebsocketConsumer):
    async def connect(self):
        self.room_id = self.scope['url_route']['kwargs']['conversation_id']
        self.room_group_name = f'chat_{self.room_id}'

        user = self.scope["user"]
        if user is None or isinstance(user, AnonymousUser):
            await self.close()
            return

        is_allowed = await self.is_participant(user.id, self.room_id)
        if not is_allowed:
            await self.close()
            return

        await self.channel_layer.group_add(
            self.room_group_name,
            self.channel_name
        )
        await self.accept()

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(
            self.room_group_name,
            self.channel_name
        )

    async def receive(self, text_data):
        data = json.loads(text_data)
        message_text = data.get("message", "")
        user = self.scope["user"]

        message = await self.create_message(user.id, self.room_id, message_text)

        await self.channel_layer.group_send(
            self.room_group_name,
            {
                "type": "chat_message",
                "message": {
                    "id": message.id,
                    "sender": message.sender.username,
                    "content": message.content,
                    "created_at": message.created_at.isoformat(),
                }
            }
        )

    async def chat_message(self, event):
        await self.send(text_data=json.dumps(event["message"]))

    # =====================
    # DATABASE METHODS
    # =====================

    @database_sync_to_async
    def is_participant(self, user_id, room_id):
        try:
            room = ChatRoom.objects.get(id=room_id)
            return room.employer_id == user_id or room.seeker_id == user_id
        except ChatRoom.DoesNotExist:
            return False

    @database_sync_to_async
    def create_message(self, user_id, room_id, content):
        user = User.objects.get(id=user_id)
        room = ChatRoom.objects.get(id=room_id)
        return ChatMessage.objects.create(
            room=room,
            sender=user,
            content=content,
            message_type='text'
        )
