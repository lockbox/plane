# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

import pytest
from django.core.management import call_command

from plane.license.models import InstanceConfiguration

OAUTH_TOGGLE_KEYS = [
    "IS_GOOGLE_ENABLED",
    "IS_GITHUB_ENABLED",
    "IS_GITLAB_ENABLED",
    "IS_GITEA_ENABLED",
]


@pytest.fixture
def secret_key_env(monkeypatch):
    """configure_instance raises CommandError without SECRET_KEY in the environment."""
    monkeypatch.setenv("SECRET_KEY", "test-secret-key-for-configure-instance")


@pytest.mark.unit
class TestConfigureInstanceOAuthToggles:
    """Checks that configure_instance seeds every OAuth provider toggle row
    (IS_GOOGLE_ENABLED, IS_GITHUB_ENABLED, IS_GITLAB_ENABLED,
    IS_GITEA_ENABLED) independently: each missing row is created regardless
    of which rows already exist, and existing rows are never modified."""

    @pytest.mark.django_db
    def test_all_oauth_toggle_rows_created_on_fresh_instance(self, secret_key_env):
        """Checks that a single run on a fresh database creates all four
        IS_*_ENABLED rows."""
        call_command("configure_instance")

        existing = set(InstanceConfiguration.objects.filter(key__in=OAUTH_TOGGLE_KEYS).values_list("key", flat=True))
        assert existing == set(OAUTH_TOGGLE_KEYS)

    @pytest.mark.django_db
    def test_missing_google_row_created_when_other_toggle_rows_exist(self, secret_key_env):
        """Checks that the command backfills missing toggle rows when other
        toggle rows already exist: with only IS_GITEA_ENABLED present, a run
        creates the remaining three."""
        InstanceConfiguration.objects.create(
            key="IS_GITEA_ENABLED", value="0", category="AUTHENTICATION", is_encrypted=False
        )
        assert not InstanceConfiguration.objects.filter(key="IS_GOOGLE_ENABLED").exists()

        call_command("configure_instance")

        existing = set(InstanceConfiguration.objects.filter(key__in=OAUTH_TOGGLE_KEYS).values_list("key", flat=True))
        assert existing == set(OAUTH_TOGGLE_KEYS)

    @pytest.mark.django_db
    def test_existing_toggle_values_are_preserved(self, secret_key_env):
        """Checks that re-running the command preserves a value an admin
        already set through the admin panel (e.g. toggle ON = \"1\") and
        creates no duplicate rows."""
        call_command("configure_instance")
        InstanceConfiguration.objects.filter(key="IS_GOOGLE_ENABLED").update(value="1")

        call_command("configure_instance")

        assert InstanceConfiguration.objects.get(key="IS_GOOGLE_ENABLED").value == "1"
        assert InstanceConfiguration.objects.filter(key="IS_GOOGLE_ENABLED").count() == 1

    @pytest.mark.django_db
    def test_google_enabled_when_credentials_in_environment(self, secret_key_env, monkeypatch, settings):
        """Checks that the toggle row is seeded enabled (\"1\") when both
        Google OAuth credentials are present in the environment.

        SKIP_ENV_VAR is disabled so get_configuration_value resolves from the
        environment; with the default (DB-first) resolution the credential rows
        are seeded from an import-time environment snapshot that a test cannot
        influence."""
        settings.SKIP_ENV_VAR = False
        monkeypatch.setenv("GOOGLE_CLIENT_ID", "client-id-from-env")
        monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "client-secret-from-env")

        call_command("configure_instance")

        assert InstanceConfiguration.objects.get(key="IS_GOOGLE_ENABLED").value == "1"

    @pytest.mark.django_db
    def test_github_disabled_without_credentials(self, secret_key_env, monkeypatch, settings):
        """Checks that the toggle row is seeded disabled (\"0\") when
        GITHUB_CLIENT_ID is absent from the environment.

        SKIP_ENV_VAR is disabled for the same reason as the enabled-path test:
        it makes the delenv isolation actually effective."""
        settings.SKIP_ENV_VAR = False
        monkeypatch.delenv("GITHUB_CLIENT_ID", raising=False)
        monkeypatch.delenv("GITHUB_CLIENT_SECRET", raising=False)

        call_command("configure_instance")

        assert InstanceConfiguration.objects.get(key="IS_GITHUB_ENABLED").value == "0"
