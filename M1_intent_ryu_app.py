from ryu.base import app_manager
from ryu.app.wsgi import WSGIApplication, ControllerBase, route
from webob import Response
import json


class IntentController(ControllerBase):

    def __init__(self, req, link, data, **config):
        super(IntentController, self).__init__(req, link, data, **config)
        self.app = data['intent_app']

    @route('intent', '/intent', methods=['POST'])
    def receive_intent(self, req, **kwargs):
        try:
            intent = json.loads(req.body.decode('utf-8'))

            print("\n========== INTENT RECEIVED ==========")
            print(json.dumps(intent, indent=4))
            print("=====================================\n")

            response = {
                "status": "received",
                "message": "Intent received successfully",
                "intent": intent
            }

            return Response(
                content_type='application/json',
                body=json.dumps(response).encode('utf-8'),
                status=200
            )

        except (ValueError, UnicodeDecodeError):
            return Response(
                content_type='application/json',
                body=json.dumps({"error": "Invalid JSON"}).encode('utf-8'),
                status=400
            )


class IntentRyuApp(app_manager.RyuApp):

    _CONTEXTS = {
        'wsgi': WSGIApplication
    }

    def __init__(self, *args, **kwargs):
        super(IntentRyuApp, self).__init__(*args, **kwargs)

        wsgi = kwargs['wsgi']
        wsgi.register(
            IntentController,
            {'intent_app': self}
        )

        self.logger.info("Intent Ryu App initialized")
