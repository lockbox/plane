# Copyright (c) 2023-present Plane Software, Inc. and contributors
# SPDX-License-Identifier: AGPL-3.0-only
# See the LICENSE file for details.

# Python imports
import os

# Django imports
from django.core.management.base import BaseCommand, CommandError

# Module imports
from plane.license.models import InstanceConfiguration
from plane.utils.instance_config_variables import instance_config_variables


class Command(BaseCommand):
    help = "Configure instance variables"

    def handle(self, *args, **options):
        from plane.license.utils.encryption import encrypt_data
        from plane.license.utils.instance_value import get_configuration_value

        mandatory_keys = ["SECRET_KEY"]

        for item in mandatory_keys:
            if not os.environ.get(item):
                raise CommandError(f"{item} env variable is required.")

        for item in instance_config_variables:
            obj, created = InstanceConfiguration.objects.get_or_create(key=item.get("key"))
            if created:
                obj.category = item.get("category")
                obj.is_encrypted = item.get("is_encrypted", False)
                if item.get("is_encrypted", False):
                    obj.value = encrypt_data(item.get("value"))
                else:
                    obj.value = item.get("value")
                obj.save()
                self.stdout.write(self.style.SUCCESS(f"{obj.key} loaded with value from environment variable."))
            else:
                self.stdout.write(self.style.WARNING(f"{obj.key} configuration already exists"))

        # OAuth provider toggle rows. Seeded per key so that one existing row
        # does not block the others from being seeded (e.g. IS_GITEA_ENABLED,
        # which the loop above always creates, must not block the Google,
        # GitHub, and GitLab rows).
        #
        # Each entry maps a toggle key to the credential lookups the original
        # per-provider blocks passed to get_configuration_value(); lookup keys,
        # ordering, and environment defaults are preserved exactly.
        # NOTE: IS_GITEA_ENABLED entry is normally pre-seeded by the
        # loop above and kept here for parity.
        oauth_provider_credentials = {
            "IS_GOOGLE_ENABLED": [
                {"key": "GOOGLE_CLIENT_ID", "default": os.environ.get("GOOGLE_CLIENT_ID", "")},
                {"key": "GOOGLE_CLIENT_SECRET", "default": os.environ.get("GOOGLE_CLIENT_SECRET", "0")},
            ],
            "IS_GITHUB_ENABLED": [
                {"key": "GITHUB_CLIENT_ID", "default": os.environ.get("GITHUB_CLIENT_ID", "")},
                {"key": "GITHUB_CLIENT_SECRET", "default": os.environ.get("GITHUB_CLIENT_SECRET", "0")},
            ],
            "IS_GITLAB_ENABLED": [
                {"key": "GITLAB_HOST", "default": os.environ.get("GITLAB_HOST", "https://gitlab.com")},
                {"key": "GITLAB_CLIENT_ID", "default": os.environ.get("GITLAB_CLIENT_ID", "")},
                {"key": "GITLAB_CLIENT_SECRET", "default": os.environ.get("GITLAB_CLIENT_SECRET", "")},
            ],
            "IS_GITEA_ENABLED": [
                {"key": "GITEA_HOST", "default": os.environ.get("GITEA_HOST", "")},
                {"key": "GITEA_CLIENT_ID", "default": os.environ.get("GITEA_CLIENT_ID", "")},
                {"key": "GITEA_CLIENT_SECRET", "default": os.environ.get("GITEA_CLIENT_SECRET", "")},
            ],
        }

        for key, credential_keys in oauth_provider_credentials.items():
            # Never overwrite an existing row; instance admins may have
            # changed the value from the admin panel.
            if InstanceConfiguration.objects.filter(key=key).exists():
                self.stdout.write(self.style.WARNING(f"{key} configuration already exists"))
                continue

            # get_configuration_value() resolves existing instance
            # configuration rows first (when SKIP_ENV_VAR is enabled) and
            # falls back to the environment defaults above, so a toggle
            # backfilled on upgrade reflects credentials already configured
            # on the instance.
            credential_values = get_configuration_value(credential_keys)
            value = "1" if all(bool(credential) for credential in credential_values) else "0"
            InstanceConfiguration.objects.create(
                key=key,
                value=value,
                category="AUTHENTICATION",
                is_encrypted=False,
            )
            self.stdout.write(self.style.SUCCESS(f"{key} loaded with value from environment variable."))
