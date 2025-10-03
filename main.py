import os

import tornado.web
import json
import logging
from urllib.parse import urlencode
from tornado.httpclient import AsyncHTTPClient, HTTPRequest, HTTPError
import tornado.options
from helper.authentication_validator import validate_jwt


class App(tornado.web.Application):
    def __init__(self, handlers, **kwargs):
        super().__init__(handlers, **kwargs)


class BaseHandler(tornado.web.RequestHandler):
    def write_json(self, obj, status_code=200):
        self.set_header("Content-Type", "application/json")
        self.set_status(status_code)
        self.write(json.dumps(obj))


class ListingHandler(BaseHandler):
    listing_service_base_url = "http://localhost:6000"
    users_service_base_url = "http://localhost:6001"

    @tornado.gen.coroutine
    def get(self):
        try:
            yield validate_jwt(self.request.headers.get("Authorization"))
        except HTTPError as e:
            logging.exception(f"Unauthorized. {str(e)}")
            self.write_json({"result": False, "error": "Unauthorized"}, status_code=e.code)
            return
        page_num = self.get_argument("page_num", 1)
        page_size = self.get_argument("page_size", 10)
        try:
            page_num = int(page_num)
        except:
            logging.exception(f"Error while parsing page_num : {page_num}")
            self.write_json({"result": False, "error": "Invalid page_num"}, status_code=400)
            return

        try:
            page_size = int(page_size)
        except:
            logging.exception(f"Error while parsing page_size : {page_size}")
            self.write_json({"result": False, "error": "Invalid page_size"}, status_code=400)
            return

        user_id = self.get_argument("user_id", None)
        if user_id is not None:
            user_id, error = self._validate_user_id(user_id)
            if error is not None:
                logging.exception(f"Failed to get user_id, {error}")
                self.write_json({"result": False, "error": error}, status_code=400)
                return
            request = {
                "user_id": user_id,
                "page_size": page_size,
                "page_num": page_num
            }
        else:
            request = {
                "page_size": page_size,
                "page_num": page_num
            }

        requestEncoded = urlencode(request)
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Com-X-Key": os.getenv("COM_X_KEY")
        }

        client = AsyncHTTPClient()
        try:
            response_listings = yield client.fetch(
                HTTPRequest(
                    url=self.listing_service_base_url + "/listings",
                    method="GET",
                    headers=headers,
                    body=requestEncoded,
                    allow_nonstandard_methods=True
                )
            )
            listings_data = json.loads(response_listings.body.decode("utf-8"))
            listings = listings_data['listings']
            # logging.info(f"test {x}")
            responses = []
            for i in range(len(listings)):
                user_id = listings[i]['user_id']
                # logging.info(f"test {listings[i]['user_id']}")
                try:
                    response_user = yield client.fetch(
                        HTTPRequest(
                            url=self.users_service_base_url + f"/users/{user_id}",
                            method="GET",
                            headers=headers,
                        )
                    )
                    user = json.loads(response_user.body.decode("utf-8"))
                    # logging.info(f"test {user}")
                    response = {
                        "id": listings[i]['id'],
                        "listing_type": listings[i]['listing_type'],
                        "price": listings[i]['price'],
                        "created_at": listings[i]['created_at'],
                        "updated_at": listings[i]['updated_at'],
                        "user": {
                            "id": user["user"]['id'],
                            "name": user["user"]['name'],
                            "created_at": user["user"]['created_at'],
                            "updated_at": user["user"]['updated_at'],
                        }
                    }
                    responses.append(response)
                except HTTPError as e:
                    if e.response and e.response.body:
                        try:
                            error_data = json.loads(e.response.body)
                            self.write_json(error_data, status_code=e.code)
                            return
                        except Exception:
                            self.write_json({"result": False, "error": "Unknown error"}, status_code=e.code)
                            return
                    else:
                        self.write_json({"result": False, "error": str(e)}, status_code=400)
                        return
                except ConnectionRefusedError:
                    logging.exception("User service is down (connection refused)")
                    self.write_json({"result": False, "error": "Internal Server Error"}, status_code=503)
                    return
                except Exception as e:
                    logging.exception(f"Failed to get users, {e}")
                    self.write_json({"result": False, "error": "Failed to get users"}, status_code=400)
                    return

            self.write_json({"result": True, "listings": responses}, status_code=200)
        except HTTPError as e:
            if e.response and e.response.body:
                try:
                    error_data = json.loads(e.response.body)
                    self.write_json(error_data, status_code=e.code)
                except Exception:
                    self.write_json({"result": False, "error": "Unknown error"}, status_code=e.code)
            else:
                self.write_json({"result": False, "error": str(e)}, status_code=400)
        except ConnectionRefusedError:
            logging.exception("Listing service is down (connection refused)")
            self.write_json({"result": False, "error": "Service unavailable"}, status_code=503)
        except Exception as e:
            logging.exception(f"Failed to get listings, {e}")
            self.write_json({"result": False, "error": "Failed to get listings"}, status_code=400)

    @tornado.gen.coroutine
    def post(self):
        try:
            yield validate_jwt(self.request.headers.get("Authorization"))
        except HTTPError as e:
            logging.exception(f"Unauthorized. {str(e)}")
            self.write_json({"result": False, "error": "Unauthorized"}, status_code=e.code)
            return
        client = AsyncHTTPClient()
        try:
            body = json.loads(self.request.body)
            user_id, error = self._validate_user_id(body.get("user_id"))
            if error is not None:
                logging.exception(f"Invalid User ID: {error}")
                self.write_json({"result": False, "error": "Invalid User ID"}, status_code=400)
                return
            # we make sure user is exists in database
            _ = yield client.fetch(HTTPRequest(
                url = self.users_service_base_url + f"/users/{user_id}",
                method = "GET",
                headers = {
                    "Com-X-Key": os.getenv("COM_X_KEY")
                }
            ))
            listing_type = body.get("listing_type")
            price = body.get("price")
        except HTTPError as e:
            if e.response and e.response.body:
                try:
                    error_data = json.loads(e.response.body)
                    self.write_json(error_data, status_code=e.code)
                    return
                except Exception:
                    self.write_json({"result": False, "error": "Unknown error"}, status_code=e.code)
                    return
            else:
                self.write_json({"result": False, "error": str(e)}, status_code=400)
                return
        except ConnectionRefusedError:
            logging.exception("Listing service is down (connection refused)")
            self.write_json({"result": False, "error": "Service unavailable"}, status_code=503)
            return
        except Exception as e:
            logging.exception(f"Invalid JSON body, {e}")
            self.write_json({"result": False, "error": "Invalid JSON body"}, status_code=400)
            return

        create_listing_request_encoded = urlencode({"user_id": user_id, "listing_type": listing_type, "price": price})
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Com-X-Key": os.getenv("COM_X_KEY")
        }
        try:
            create_listing_response = yield client.fetch(HTTPRequest(
                url = self.listing_service_base_url + "/listings",
                method = "POST",
                body= create_listing_request_encoded,
                headers= headers
            ))

            response = json.loads(create_listing_response.body.decode("utf-8"))
            self.write_json({"listing": response["listing"]}, status_code=201)
        except HTTPError as e:
            if e.response and e.response.body:
                try:
                    error_data = json.loads(e.response.body)
                    self.write_json(error_data, status_code=e.code)
                except Exception:
                    self.write_json({"result": False, "error": "Unknown error"}, status_code=e.code)
            else:
                self.write_json({"result": False, "error": str(e)}, status_code=400)
        except ConnectionRefusedError:
            logging.exception("Users service is down (connection refused)")
            self.write_json({"result": False, "error": "Service unavailable"}, status_code=503)
        except Exception as e:
            logging.exception(f"Failed to create listing, {e}")
            self.write_json({"result": False, "error": "Failed to create listing"}, status_code=400)

    def _validate_user_id(self, user_id):
        try:
            user_id = int(user_id)
            if user_id == 0:
                return None, "User ID cannot be 0"
            return user_id, None
        except Exception as e:
            logging.exception(f"Error while parsing user_id : {user_id}, {e}")
            return None, "Invalid user_id"

class UsersHandler(BaseHandler):
    users_service_base_url = "http://localhost:6001"
    @tornado.gen.coroutine
    def post(self):
        try:
            yield validate_jwt(self.request.headers.get("Authorization"))
        except HTTPError as e:
            logging.exception(f"Unauthorized. {str(e)}")
            self.write_json({"result": False, "error": "Unauthorized"}, status_code=e.code)
            return
        try:
            body = json.loads(self.request.body)
            name = body.get("name")
        except Exception as e:
            logging.exception(f"Invalid JSON body, {e}")
            self.write_json({"result": False, "error": "Invalid JSON body"}, status_code=400)
            return

        request_encoded = urlencode({"name": name})
        headers = {
            "Content-Type": "application/x-www-form-urlencoded",
            "Com-X-Key": os.getenv("COM_X_KEY")
        }
        client = AsyncHTTPClient()
        try:
            create_user_response = yield client.fetch(HTTPRequest(
                url = self.users_service_base_url + "/users",
                method = "POST",
                headers = headers,
                body = request_encoded
            ))
            response = json.loads(create_user_response.body.decode("utf-8"))

            self.write_json({"user": response["user"]})
        except HTTPError as e:
            if e.response and e.response.body:
                try:
                    error_data = json.loads(e.response.body)
                    self.write_json(error_data, status_code=e.code)
                except Exception:
                    self.write_json({"result": False, "error": "Unknown error"}, status_code=e.code)
            else:
                self.write_json({"result": False, "error": str(e)}, status_code=400)
        except ConnectionRefusedError:
            logging.exception("Users service is down (connection refused)")
            self.write_json({"result": False, "error": "Service unavailable"}, status_code=503)
        except Exception as e:
            logging.exception(f"Failed to create user, {e}")
            self.write_json({"result": False, "error": "Failed to create user"}, status_code=400)


def make_app(options):
    return App([
        (r"/public-api/listings", ListingHandler),
        (r"/public-api/users", UsersHandler)
    ], debug=options.debug)

if __name__ == "__main__":
    tornado.options.define("port", default=6002)
    tornado.options.define("debug", default=True)
    tornado.options.parse_command_line()
    options = tornado.options.options

    app = make_app(options)
    app.listen(options.port)
    logging.info(f"Service is running at port {options.port}, debug level is {options.debug}")

    tornado.ioloop.IOLoop.instance().start()

