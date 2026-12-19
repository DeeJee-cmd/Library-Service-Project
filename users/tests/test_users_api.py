from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

User = get_user_model()

CREATE_URL = reverse("users:create")
TOKEN_URL = reverse("users:token_obtain_pair")
REFRESH_URL = reverse("users:token_refresh")
ME_URL = reverse("users:manage")


class UserModelTests(APITestCase):
    def test_create_user_with_email(self):
        user = User.objects.create_user("Test@EXAMPLE.com", "pass12345")
        self.assertEqual(user.email, "Test@example.com")
        self.assertTrue(user.check_password("pass12345"))
        self.assertFalse(user.is_staff)
        self.assertEqual(str(user), "Test@example.com")

    def test_create_user_without_email_fails(self):
        with self.assertRaises(ValueError):
            User.objects.create_user("", "pass12345")

    def test_create_superuser(self):
        user = User.objects.create_superuser("root@example.com", "pass12345")
        self.assertTrue(user.is_staff)
        self.assertTrue(user.is_superuser)

    def test_create_superuser_requires_flags(self):
        with self.assertRaises(ValueError):
            User.objects.create_superuser("a@example.com", "p", is_staff=False)
        with self.assertRaises(ValueError):
            User.objects.create_superuser("b@example.com", "p", is_superuser=False)


class UserRegistrationTests(APITestCase):
    def test_register_user(self):
        payload = {
            "email": "new@example.com",
            "password": "Str0ng-Pass!42",
            "first_name": "Ann",
            "last_name": "Lee",
        }
        res = self.client.post(CREATE_URL, payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertNotIn("password", res.data)
        user = User.objects.get(email="new@example.com")
        self.assertTrue(user.check_password("Str0ng-Pass!42"))

    def test_cannot_register_as_staff(self):
        payload = {
            "email": "sneaky@example.com",
            "password": "Str0ng-Pass!42",
            "is_staff": True,
        }
        res = self.client.post(CREATE_URL, payload)
        self.assertEqual(res.status_code, status.HTTP_201_CREATED)
        self.assertFalse(User.objects.get(email="sneaky@example.com").is_staff)

    def test_duplicate_email_rejected(self):
        User.objects.create_user("dup@example.com", "Str0ng-Pass!42")
        res = self.client.post(
            CREATE_URL, {"email": "dup@example.com", "password": "Str0ng-Pass!42"}
        )
        self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST)

    def test_weak_passwords_rejected(self):
        for weak in ("abc", "12345", "aaaaa", "password123", "12345678"):
            res = self.client.post(
                CREATE_URL, {"email": "x@example.com", "password": weak}
            )
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST, weak)
            self.assertIn("password", res.data)
        self.assertFalse(User.objects.filter(email="x@example.com").exists())


class JwtAuthTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user("jwt@example.com", "Str0ng-Pass!42")

    def _tokens(self):
        res = self.client.post(
            TOKEN_URL, {"email": "jwt@example.com", "password": "Str0ng-Pass!42"}
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        return res.data

    def test_obtain_token(self):
        tokens = self._tokens()
        self.assertIn("access", tokens)
        self.assertIn("refresh", tokens)

    def test_wrong_password(self):
        res = self.client.post(
            TOKEN_URL, {"email": "jwt@example.com", "password": "wrong"}
        )
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_refresh_token(self):
        tokens = self._tokens()
        res = self.client.post(REFRESH_URL, {"refresh": tokens["refresh"]})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertIn("access", res.data)

    def test_custom_authorize_header_works(self):
        tokens = self._tokens()
        res = self.client.get(ME_URL, HTTP_AUTHORIZE=f"Bearer {tokens['access']}")
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["email"], "jwt@example.com")

    def test_default_authorization_header_is_ignored(self):
        tokens = self._tokens()
        res = self.client.get(ME_URL, HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)


class ProfileTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            "me@example.com", "Str0ng-Pass!42", first_name="Old"
        )

    def test_profile_requires_auth(self):
        res = self.client.get(ME_URL)
        self.assertEqual(res.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_get_profile(self):
        self.client.force_authenticate(self.user)
        res = self.client.get(ME_URL)
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.assertEqual(res.data["email"], "me@example.com")
        self.assertNotIn("password", res.data)

    def test_patch_profile(self):
        self.client.force_authenticate(self.user)
        res = self.client.patch(ME_URL, {"first_name": "New"})
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertEqual(self.user.first_name, "New")

    def test_put_profile_changes_password_hashed(self):
        self.client.force_authenticate(self.user)
        res = self.client.put(
            ME_URL,
            {"email": "me@example.com", "password": "Br4nd-New!77", "first_name": "X"},
        )
        self.assertEqual(res.status_code, status.HTTP_200_OK)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Br4nd-New!77"))
        self.assertNotEqual(self.user.password, "Br4nd-New!77")

    def test_weak_password_rejected_on_profile_update(self):
        self.client.force_authenticate(self.user)
        for weak in ("12345", "aaaaa"):
            res = self.client.patch(ME_URL, {"password": weak})
            self.assertEqual(res.status_code, status.HTTP_400_BAD_REQUEST, weak)
        self.user.refresh_from_db()
        self.assertTrue(self.user.check_password("Str0ng-Pass!42"))

    def test_cannot_make_self_staff(self):
        self.client.force_authenticate(self.user)
        self.client.patch(ME_URL, {"is_staff": True})
        self.user.refresh_from_db()
        self.assertFalse(self.user.is_staff)
