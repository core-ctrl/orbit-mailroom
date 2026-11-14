# Acme Cloud Identity & Authentication Guide

## User Login & Access
Users access Acme Cloud services through web authentication or programmatic API credentials.

## Password Reset Workflow
1. Navigate to the login portal at `https://app.acmecloud.io/login`.
2. Click **Forgot Password** and submit your registered email address.
3. A secure 6-digit confirmation PIN or one-click magic link is delivered within 2 minutes.
4. Passwords must be at least 12 characters long and contain uppercase, lowercase, numbers, and a special character.

## Two-Factor Authentication (2FA)
- Acme Cloud supports standard TOTP authenticator apps (Google Authenticator, Authy, 1Password).
- Backup recovery codes are generated upon 2FA activation. Users can input a backup code if their authenticator device is lost.
- To reset 2FA without backup codes, an account administrator must verify the user's identity and initiate a 2FA reset from the Admin Console.

## Enterprise Single Sign-On (SSO)
- SSO integration via SAML 2.0 and OpenID Connect (OIDC) is available on Enterprise plans.
- Compatible with Okta, Microsoft Entra ID (Azure AD), Google Workspace, and PingFederate.
- Just-in-Time (JIT) user provisioning automatically creates user accounts upon first successful corporate login.

