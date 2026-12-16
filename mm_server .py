#!/usr/bin/env python3
"""マッチメイキングサーバー - 「誰かとプレイ」用
待機中のプレイヤーをマッチングし、部屋IDを発行してP2P接続を促す。
"""

import asyncio
import json
import os
import secrets
import string
from websockets.server import serve

# 待機リスト: { websocket: {fighter, stage, name} }
waiting = {}
# マッチ済みペア: { roomId: [ws1, ws2] }
matched_pairs = {}

def generate_room_id():
    return "".join(secrets.choice(string.ascii_uppercase + string.digits) for _ in range(6))

async def mm_handler(websocket):
    path = websocket.request.path if hasattr(websocket, 'request') else ""
    # /mm パスのみを受け付ける
    if path != "/mm":
        await websocket.close(1008, "Wrong path")
        return

    try:
        async for message in websocket:
            try:
                data = json.loads(message)
            except json.JSONDecodeError:
                continue

            msg_type = data.get("type")

            if msg_type == "join":
                fighter = data.get("fighter", 0)
                stage = data.get("stage", 0)
                name = data.get("name", "プレイヤー")

                # 既に待機中なら重複登録しない
                if websocket in waiting:
                    continue

                waiting[websocket] = {"fighter": fighter, "stage": stage, "name": name}
                player_count = len(waiting)

                # 待機中通知を全員に送信
                dead = []
                for ws in waiting:
                    try:
                        await ws.send(json.dumps({"type": "waiting", "players": player_count}))
                    except Exception:
                        dead.append(ws)
                for ws in dead:
                    waiting.pop(ws, None)

                # 2人揃ったらマッチング成立
                if len(waiting) >= 2:
                    players = list(waiting.items())
                    (ws1, p1), (ws2, p2) = players[0], players[1]

                    room_id = generate_room_id()
                    matched_pairs[room_id] = [ws1, ws2]

                    # 両方に matched を送信
                    try:
                        await ws1.send(json.dumps({
                            "type": "matched",
                            "roomId": room_id,
                            "role": "host"
                        }))
                    except Exception:
                        pass
                    try:
                        await ws2.send(json.dumps({
                            "type": "matched",
                            "roomId": room_id,
                            "role": "guest"
                        }))
                    except Exception:
                        pass

                    # 待機リストから削除
                    waiting.pop(ws1, None)
                    waiting.pop(ws2, None)

                    # マッチング後の待機リスト更新通知
                    dead2 = []
                    for ws in waiting:
                        try:
                            await ws.send(json.dumps({"type": "waiting", "players": len(waiting)}))
                        except Exception:
                            dead2.append(ws)
                    for ws in dead2:
                        waiting.pop(ws, None)

            elif msg_type == "leave":
                if websocket in waiting:
                    waiting.pop(websocket, None)
                    dead = []
                    for ws in waiting:
                        try:
                            await ws.send(json.dumps({"type": "waiting", "players": len(waiting)}))
                        except Exception:
                            dead.append(ws)
                    for ws in dead:
                        waiting.pop(ws, None)

    except Exception:
        pass
    finally:
        if websocket in waiting:
            waiting.pop(websocket, None)
        try:
            await websocket.close()
        except Exception:
            pass

async def main():
    port = int(os.environ.get("PORT", 8081))
    async with serve(mm_handler, "0.0.0.0", port):
        print(f"Matchmaking server listening on ws://0.0.0.0:{port}/mm")
        await asyncio.Future()  # run forever

if __name__ == "__main__":
    asyncio.run(main())
