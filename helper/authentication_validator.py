import json
import logging

import jwt
import os
from tornado.httpclient import AsyncHTTPClient, HTTPRequest, HTTPError
import tornado

SECRET_KEY = os.getenv("JWT_KEY")
url = "http://localhost:6001"

@tornado.gen.coroutine
def validate_jwt(jwt_token):
    try:
        if not jwt_token:
            raise HTTPError(code=401, message="Unauthorized")
        sliced = jwt_token.split()
        if len(sliced) != 2 or sliced[0].lower() != "bearer":
            raise HTTPError(code=401, message="Unauthorized")
        token = sliced[1]
        payload = jwt.decode(token, SECRET_KEY, algorithms=["HS256"])
        user_id = payload.get("user_id")
        if not user_id:
            raise HTTPError(code=401, message="Unauthorized")
        client = AsyncHTTPClient()
        headers = {
            "Com-X-Key": os.getenv("COM_X_KEY")
        }
        try:
            response = yield client.fetch(HTTPRequest(
                url=url + f"/users/{user_id}",
                method="GET",
                headers=headers
            ))
            user_data = json.loads(response.body.decode("utf-8"))
            if not user_data["user"]["id"]:
                raise HTTPError(code=401, message="Unauthorized")
        except HTTPError as e:
            if e.response and e.response.body:
                try:
                    error_data = json.loads(e.response.body)
                    raise HTTPError(code=e.code, message=error_data)
                except Exception:
                    raise HTTPError(code=e.code, message="Unknown error")
            else:
                raise HTTPError(code=400, message=str(e))
        except ConnectionRefusedError:
            logging.exception("Users service is down (connection refused)")
            raise HTTPError(code=503, message="Service unavailable")
        except Exception as e:
            raise HTTPError(code=400, message=str(e))
    except Exception as e:
        raise HTTPError(code=401, message="Failed to authenticate user")
    except jwt.ExpiredSignatureError:
        raise HTTPError(code=401, message="Token is expired")
    except jwt.InvalidTokenError:
        raise HTTPError(code=401, message="Invalid token")
