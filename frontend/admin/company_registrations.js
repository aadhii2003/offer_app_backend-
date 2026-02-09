// Helper: Escape HTML to prevent XSS
function escapeHtml(s) {
  return String(s || '').replace(/[&<>"']/g, m => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[m]));
}

// Helper: Show notification messages
function showMessage(elementId, message, type = 'success') {
  const el = document.getElementById(elementId);
  if (!el) return;
  el.textContent = message;
  el.className = 'message show ' + type;
  setTimeout(() => {
    el.classList.remove('show');
    el.textContent = '';
  }, 4000);
}

// Helper: Format date
function formatDate(dateString) {
  if (!dateString) return 'N/A';
  const date = new Date(dateString);
  return date.toLocaleDateString() + ' ' + date.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
}

document.addEventListener('DOMContentLoaded', () => {
  // Check authentication
  const token = localStorage.getItem('d4d_token');
  if (!token) {
    window.location.href = '/admin-frontend/';
    return;
  }

  // Set user email
  const userEmailEl = document.getElementById('userEmail');
  if (userEmailEl) {
    const userEmail = localStorage.getItem('d4d_user_email') || 'admin@d4d.com';
    userEmailEl.textContent = userEmail;
  }

  // Logout handler
  document.getElementById('logout')?.addEventListener('click', () => {
    localStorage.clear();
    window.location.href = '/admin-frontend/';
  });

  // DOM Elements
  const registrationsList = document.getElementById('registrationsList');
  const statusFilter = document.getElementById('statusFilter');
  const refreshBtn = document.getElementById('refreshBtn');
  const rejectModal = document.getElementById('rejectModal');
  const closeModal = document.getElementById('closeModal');
  const rejectForm = document.getElementById('rejectForm');

  if (closeModal && rejectModal && rejectForm) {
    closeModal.addEventListener('click', () => {
      rejectModal.classList.remove('show');
      rejectForm.reset();
      const msg = document.getElementById('rejectMsg');
      if (msg) msg.className = 'message';
    });
  }

  let currentRegistrations = [];

  // Load registrations
  async function loadRegistrations(status = '') {
    try {
      registrationsList.innerHTML = '<div class="loading">Loading registrations...</div>';

      const url = status
        ? `/admin/company-registrations?status_filter=${status}`
        : '/admin/company-registrations';

      const res = await fetch(url, {
        headers: {
          'Authorization': 'Bearer ' + token,
          'Content-Type': 'application/json'
        }
      });

      if (!res.ok) {
        throw new Error('Failed to load registrations');
      }

      const data = await res.json();
      currentRegistrations = data.registrations || [];

      renderRegistrations(currentRegistrations);
    } catch (error) {
      registrationsList.innerHTML = `
        <div style="text-align: center; padding: 2rem; color: #ef4444;">
          Error loading registrations: ${error.message}
        </div>
      `;
    }
  }

  // Render registrations list
  function renderRegistrations(registrations) {
    if (registrations.length === 0) {
      registrationsList.innerHTML = `
        <div style="text-align: center; padding: 2rem; color: var(--text-muted);">
          No company registrations found.
        </div>
      `;
      return;
    }

    registrationsList.innerHTML = registrations.map(reg => `
      <div class="item">
        <div class="item-info">
          <div class="item-name">${escapeHtml(reg.company_name)}</div>
          <div class="item-details">
            <i class="fas fa-user-circle" style="width:16px;"></i> ${escapeHtml(reg.contact_person)} 
            <span style="opacity:0.6; margin:0 5px;">|</span>
            <i class="fas fa-envelope" style="width:16px;"></i> ${escapeHtml(reg.contact_email)}
          </div>
          <div class="item-details">
            <i class="fas fa-briefcase" style="width:16px;"></i> ${escapeHtml(reg.business_category)}
            <span style="opacity:0.6; margin:0 5px;">|</span>
            <i class="fas fa-map-marker-alt" style="width:16px;"></i> ${escapeHtml(reg.locations)}
          </div>
          <div class="item-details" style="margin-top:4px; font-size:0.8rem; opacity:0.7;">
             Submitted: ${formatDate(reg.submitted_at)}
          </div>
          ${reg.trade_license ? `
          <div class="item-details" style="margin-top:4px;">
            <a href="${escapeHtml(reg.trade_license)}" target="_blank" style="color: var(--primary); text-decoration:none;">
              <i class="fas fa-file-alt"></i> View Trade License
            </a>
          </div>` : ''}
        </div>

        <div class="item-actions" style="display:flex; flex-direction:column; align-items:flex-end; gap:8px;">
           <span class="status-badge ${reg.status === 'approved' ? 'status-active' : reg.status === 'rejected' ? 'text-danger' : 'status-pending'}">
              ${reg.status.toUpperCase()}
           </span>
           
           <div style="display:flex; gap:8px;">
             <button class="btn-primary" style="padding:0.4rem 0.8rem; font-size:0.8rem; background:var(--secondary);" onclick="viewRegistration(${reg.id})">
               Details
             </button>
             
             ${reg.status === 'pending' ? `
             <button class="btn-primary" style="padding:0.4rem 0.8rem; font-size:0.8rem; background:var(--success);" onclick="approveRegistration(${reg.id}, '${escapeHtml(reg.company_name)}')">
               Approve
             </button>
             <button class="btn-primary" style="padding:0.4rem 0.8rem; font-size:0.8rem; background:var(--error);" onclick="openRejectModal(${reg.id})">
               Reject
             </button>
             ` : ''}
           </div>
        </div>
      </div>
    `).join('');
  }

  // View registration details
  window.viewRegistration = async function (regId) {
    try {
      const res = await fetch(`/admin/company-registrations/${regId}`, {
        headers: {
          'Authorization': 'Bearer ' + token,
          'Content-Type': 'application/json'
        }
      });

      if (!res.ok) {
        throw new Error('Failed to load registration details');
      }

      const reg = await res.json();

      // Show details in alert (you can enhance this with a modal)
      const details = `
Company Registration Details:

Company Name: ${reg.company_name}
Business Category: ${reg.business_category}
Country: ${reg.country}
City: ${reg.city}
Contact Number: ${reg.contact_person}
Contact Email: ${reg.contact_email}
Status: ${reg.status}
Submitted: ${formatDate(reg.submitted_at)}
${reg.reviewed_at ? `Reviewed: ${formatDate(reg.reviewed_at)}` : ''}
${reg.trade_license ? `Trade License: ${reg.trade_license}` : 'No trade license provided'}
${reg.reviewer ? `Reviewed by: ${reg.reviewer.email}` : ''}
      `.trim();

      alert(details);
    } catch (error) {
      alert('Error loading registration details: ' + error.message);
    }
  };

  // Approve registration
  window.approveRegistration = async function (regId, companyName) {
    if (!confirm(`Approve registration for "${companyName}"?\n\nThis will create a company account and activate it.`)) {
      return;
    }

    try {
      const res = await fetch(`/admin/company-registrations/${regId}/approve`, {
        method: 'PUT',
        headers: {
          'Authorization': 'Bearer ' + token,
          'Content-Type': 'application/json'
        }
      });

      if (!res.ok) {
        const error = await res.json();
        throw new Error(error.detail || 'Failed to approve registration');
      }

      const result = await res.json();
      alert(`✅ Registration approved successfully!\n\nCompany ID: ${result.company_id}\nUser ID: ${result.user_id}`);

      // Refresh the list
      loadRegistrations(statusFilter.value);
    } catch (error) {
      alert('❌ Error approving registration: ' + error.message);
    }
  };

  // Open reject modal
  window.openRejectModal = function (regId) {
    document.getElementById('rejectRegId').value = regId;
    rejectModal.classList.add('show');
  };

  // Close modal when clicking outside
  if (rejectModal && closeModal) {
    rejectModal.addEventListener('click', (e) => {
      if (e.target === rejectModal) {
        closeModal.click();
      }
    });
  }

  // Handle reject form submission
  if (rejectForm) {
    rejectForm.addEventListener('submit', async (e) => {
      e.preventDefault();

      const regId = document.getElementById('rejectRegId').value;
      const reason = document.getElementById('rejectionReason').value.trim();

      try {
        const res = await fetch(`/admin/company-registrations/${regId}/reject`, {
          method: 'PUT',
          headers: {
            'Authorization': 'Bearer ' + token,
            'Content-Type': 'application/json'
          },
          body: JSON.stringify({
            status: 'rejected',
            rejection_reason: reason || null
          })
        });

        if (!res.ok) {
          const error = await res.json();
          throw new Error(error.detail || 'Failed to reject registration');
        }

        const result = await res.json();
        showMessage('rejectMsg', `Registration rejected successfully. ${result.reason ? 'Reason: ' + result.reason : ''}`, 'success');

        // Close modal and refresh
        setTimeout(() => {
          closeModal.click();
          loadRegistrations(statusFilter.value);
        }, 1500);
      } catch (error) {
        showMessage('rejectMsg', 'Error rejecting registration: ' + error.message, 'error');
      }
    });
  }

  // Event listeners
  if (statusFilter) {
    statusFilter.addEventListener('change', () => {
      loadRegistrations(statusFilter.value);
    });
  }

  if (refreshBtn) {
    refreshBtn.addEventListener('click', () => {
      loadRegistrations(statusFilter.value);
    });
  }

  // Initial load
  loadRegistrations();
});