from rest_framework.exceptions import AuthenticationFailed
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from rest_framework_simplejwt.views import TokenObtainPairView, TokenRefreshView

from .permissions import IsOperator, role_for_user

class OperatorTokenSerializer(TokenObtainPairSerializer):
    def validate(self, attrs):
        result = super().validate(attrs)
        if not role_for_user(self.user):
            raise AuthenticationFailed("Invalid credentials or operator role.")
        return result

class LoginView(TokenObtainPairView):
    serializer_class = OperatorTokenSerializer
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

class RefreshView(TokenRefreshView):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth"

class MeView(APIView):
    permission_classes = [IsOperator]

    def get(self, request):
        return Response({
            "id": request.user.pk,
            "username": request.user.get_username(),
            "role": role_for_user(request.user),
        })
