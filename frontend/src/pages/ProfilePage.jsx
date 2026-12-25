import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { User, CheckCircle2, AlertCircle, LogOut, KeyRound, Eye, EyeOff } from 'lucide-react';
import { useAuth } from '../context/AuthContext';
import { ErrorBoundary } from '../components/common/ErrorBoundary';
import { api } from '../services/api';

export function ProfilePage() {
  const { user, updateProfile, logout, refreshUser } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState(user?.full_name || '');
  const [organization, setOrganization] = useState(user?.organization || '');
  const [professionalRole, setProfessionalRole] = useState(user?.professional_role || '');
  const [saving, setSaving] = useState(false);
  const [statusMsg, setStatusMsg] = useState(null);
  const [error, setError] = useState(null);

  // Change Password State
  const [currentPassword, setCurrentPassword] = useState('');
  const [newPassword, setNewPassword] = useState('');
  const [confirmNewPassword, setConfirmNewPassword] = useState('');
  const [showPasswords, setShowPasswords] = useState(false);
  const [changingPassword, setChangingPassword] = useState(false);
  const [pwdError, setPwdError] = useState(null);

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setStatusMsg(null);
    setError(null);
    try {
      await updateProfile({
        full_name: fullName.trim(),
        organization: organization.trim() || null,
        professional_role: professionalRole.trim() || null
      });
      setStatusMsg('Profile details updated.');
    } catch (err) {
      setError(err.message || 'Could not update profile.');
    } finally {
      setSaving(false);
    }
  };

  const handleChangePassword = async (e) => {
    e.preventDefault();
    setPwdError(null);
    if (newPassword.length < 8) {
      setPwdError('New password must be at least 8 characters long.');
      return;
    }
    if (newPassword !== confirmNewPassword) {
      setPwdError('New passwords do not match.');
      return;
    }
    setChangingPassword(true);
    try {
      const res = await api.changePassword({
        current_password: currentPassword,
        new_password: newPassword,
        confirm_password: confirmNewPassword,
      });
      setCurrentPassword('');
      setNewPassword('');
      setConfirmNewPassword('');
      navigate('/login', {
        replace: true,
        state: {
          registeredMessage:
            res?.message || 'Password updated successfully. Please sign in with your new password.',
        },
      });
      await refreshUser();
    } catch (err) {
      setPwdError(err.message || 'Unable to change password.');
    } finally {
      setChangingPassword(false);
    }
  };

  return (
    <ErrorBoundary fallbackTitle="Profile Notice">
      <div style={{ maxWidth: '640px', display: 'flex', flexDirection: 'column', gap: '20px' }}>
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <User size={18} color="var(--color-primary)" />
              <h1 style={{ fontSize: '18px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                Account Profile
              </h1>
            </div>
            <span className="badge badge-neutral">{user?.role}</span>
          </div>

          {statusMsg && (
            <div style={{ padding: '10px 12px', backgroundColor: 'var(--color-positive-bg)', border: '1px solid var(--color-positive-subtle)', borderRadius: '4px', color: 'var(--color-positive)', fontSize: '12px', display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '14px' }}>
              <CheckCircle2 size={15} /> {statusMsg}
            </div>
          )}

          {error && (
            <div style={{ padding: '10px 12px', backgroundColor: 'var(--color-negative-bg)', border: '1px solid var(--color-negative-subtle)', borderRadius: '4px', color: 'var(--color-negative)', fontSize: '12px', display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '14px' }}>
              <AlertCircle size={15} /> {error}
            </div>
          )}

          <form onSubmit={handleSave} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
            <div>
              <label style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: '5px' }}>
                Email address
              </label>
              <input
                type="text"
                value={user?.email || ''}
                disabled
                style={{ width: '100%', padding: '8px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)', backgroundColor: '#F8FAFC', color: 'var(--color-text-secondary)' }}
              />
            </div>

            <div>
              <label htmlFor="prof-name" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: '5px' }}>
                Full name
              </label>
              <input
                id="prof-name"
                type="text"
                required
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
                style={{ width: '100%', padding: '8px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
              />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(220px, 100%), 1fr))', gap: '12px' }}>
              <div>
                <label htmlFor="prof-org" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: '5px' }}>
                  Organization
                </label>
                <input
                  id="prof-org"
                  type="text"
                  value={organization}
                  onChange={(e) => setOrganization(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
                />
              </div>
              <div>
                <label htmlFor="prof-role" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: '5px' }}>
                  Professional role
                </label>
                <input
                  id="prof-role"
                  type="text"
                  value={professionalRole}
                  onChange={(e) => setProfessionalRole(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
                />
              </div>
            </div>

            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px', marginTop: '8px', paddingTop: '14px', borderTop: '1px solid var(--color-border-subtle)' }}>
              <button type="submit" disabled={saving} className="btn btn-primary" style={{ fontSize: '13px' }}>
                {saving ? 'Saving...' : 'Save Changes'}
              </button>
              <button type="button" onClick={logout} className="btn btn-secondary" style={{ fontSize: '13px', color: 'var(--color-negative)' }}>
                <LogOut size={14} /> Sign Out
              </button>
            </div>
          </form>
        </div>

        {/* Security & Password Management */}
        <div className="enterprise-card" style={{ marginBottom: 0 }}>
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px', marginBottom: '12px' }}>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <KeyRound size={18} color="var(--color-primary)" />
              <h2 style={{ fontSize: '16px', fontWeight: 700, color: 'var(--color-text-primary)' }}>
                Security &amp; Change Password
              </h2>
            </div>
            <button
              type="button"
              onClick={() => setShowPasswords(!showPasswords)}
              className="btn btn-secondary"
              style={{ fontSize: '11.5px', padding: '4px 10px' }}
              aria-label={showPasswords ? 'Hide password fields' : 'Show password fields'}
            >
              {showPasswords ? <EyeOff size={13} /> : <Eye size={13} />}
              <span>{showPasswords ? 'Hide' : 'Show'}</span>
            </button>
          </div>
          <p style={{ fontSize: '12.5px', color: 'var(--color-text-secondary)', marginBottom: '16px', lineHeight: 1.5 }}>
            Updating your password revokes all active EquityLens sessions and outstanding reset links, requiring you to sign in again.
          </p>

          {pwdError && (
            <div
              role="alert"
              style={{
                padding: '10px 12px',
                backgroundColor: 'var(--color-negative-bg)',
                border: '1px solid var(--color-negative-subtle)',
                borderRadius: '4px',
                color: 'var(--color-negative)',
                fontSize: '12px',
                display: 'flex',
                alignItems: 'center',
                gap: '8px',
                marginBottom: '14px',
              }}
            >
              <AlertCircle size={15} /> <span>{pwdError}</span>
            </div>
          )}

          <form onSubmit={handleChangePassword} style={{ display: 'flex', flexDirection: 'column', gap: '14px' }}>
            <div>
              <label htmlFor="prof-curr-pwd" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: '5px' }}>
                Current password *
              </label>
              <input
                id="prof-curr-pwd"
                type={showPasswords ? 'text' : 'password'}
                required
                autoComplete="current-password"
                maxLength={128}
                value={currentPassword}
                onChange={(e) => setCurrentPassword(e.target.value)}
                placeholder="Enter your current password"
                style={{ width: '100%', padding: '8px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
              />
            </div>

            <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(min(220px, 100%), 1fr))', gap: '12px' }}>
              <div>
                <label htmlFor="prof-new-pwd" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: '5px' }}>
                  New password *
                </label>
                <input
                  id="prof-new-pwd"
                  type={showPasswords ? 'text' : 'password'}
                  required
                  minLength={8}
                  maxLength={128}
                  autoComplete="new-password"
                  value={newPassword}
                  onChange={(e) => setNewPassword(e.target.value)}
                  placeholder="At least 8 characters"
                  style={{ width: '100%', padding: '8px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
                />
              </div>
              <div>
                <label htmlFor="prof-confirm-pwd" style={{ display: 'block', fontSize: '12px', fontWeight: 600, color: 'var(--color-text-primary)', marginBottom: '5px' }}>
                  Confirm new password *
                </label>
                <input
                  id="prof-confirm-pwd"
                  type={showPasswords ? 'text' : 'password'}
                  required
                  minLength={8}
                  maxLength={128}
                  autoComplete="new-password"
                  value={confirmNewPassword}
                  onChange={(e) => setConfirmNewPassword(e.target.value)}
                  placeholder="Re-enter new password"
                  style={{ width: '100%', padding: '8px 12px', fontSize: '13px', border: '1px solid var(--color-border)', borderRadius: 'var(--radius-xs)' }}
                />
              </div>
            </div>

            <div style={{ fontSize: '11.5px', color: 'var(--color-text-secondary)' }}>
              Requirements: 8–128 characters, not a common weak password, and distinct from your email, name, and current password.
            </div>

            <div>
              <button type="submit" disabled={changingPassword} className="btn btn-primary" style={{ fontSize: '13px' }}>
                {changingPassword ? 'Updating password...' : 'Update Password'}
              </button>
            </div>
          </form>
        </div>
      </div>
    </ErrorBoundary>
  );
}

export default ProfilePage;
