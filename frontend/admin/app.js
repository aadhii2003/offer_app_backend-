// Helper: Escape HTML to prevent XSS
function escapeHtml(s) {
  return String(s || '').replace(/[&<>'"]/g, m => ({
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

document.addEventListener('DOMContentLoaded', () => {
  // 1. AUTHENTICATION CHECK
  // If we are on the login page (index.html or root), handle login
  const loginForm = document.getElementById('loginForm');
  if (loginForm) {
    loginForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const msg = document.getElementById('msg');
      const email = document.getElementById('email').value.trim();
      const password = document.getElementById('password').value;

      try {
        const res = await fetch('/auth/login', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ email, password })
        });

        if (!res.ok) {
          const err = await res.json().catch(() => ({ detail: 'Login failed' }));
          msg.textContent = err.detail || 'Login failed';
          msg.style.color = '#ef4444';
          return;
        }

        const data = await res.json();
        localStorage.setItem('d4d_token', data.access_token);
        localStorage.setItem('d4d_role', data.role || '');
        window.location.href = '/admin-frontend/dashboard.html';
      } catch (error) {
        msg.textContent = 'Network error';
        msg.style.color = '#ef4444';
      }
    });
    return; // Stop here if on login page
  }

  // 2. DASHBOARD LOGIC (Runs on dashboard.html)

  // Check Token
  const token = localStorage.getItem('d4d_token');
  const path = window.location.pathname;
  const isLoginPage = path.endsWith('/admin-frontend/') || path.endsWith('/admin-frontend') || path.endsWith('index.html');

  if (!token && !isLoginPage) {
    window.location.href = '/admin-frontend/';
    return;
  }

  // Logout Logic
  document.getElementById('logout')?.addEventListener('click', () => {
    localStorage.clear();
    window.location.href = '/admin-frontend/';
  });

  // Add refresh functionality for company registrations
  document.querySelector('.menu-item[href="company_registrations.html"]')?.addEventListener('click', function () {
    setTimeout(() => {
      loadCompanyRegistrations();
    }, 500); // Small delay to ensure page is loaded
  });

  // 2. DASHBOARD / MANAGEMENT LOGIC
  const catList = document.getElementById('catList');
  const subSelect = document.getElementById('sub_cat_select');
  const catForm = document.getElementById('catForm');
  const subForm = document.getElementById('subForm');
  const pendingRegs = document.getElementById('pendingRegs');
  const recentRegs = document.getElementById('recentRegs');

  // Load appropriate data based on page elements
  if (catList && catForm) {
    loadCategories();
  }

  if (pendingRegs || recentRegs) {
    loadCompanyRegistrations();
  }

  if (document.getElementById('statTotalCompanies')) {
    loadDashboardStats();
  }

  // Event Listener: Create Category
  if (catForm) {
    catForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = catForm.querySelector('button');
      btn.disabled = true;

      try {
        const name = document.getElementById('cat_name').value;
        const imageFile = document.getElementById('cat_image').files[0];
        
        let imageUrl = null;
        
        // Upload image if provided
        if (imageFile) {
          const formData = new FormData();
          formData.append('file', imageFile);
          
          // First create the category without image
          const catRes = await fetch('/admin/categories', {
            method: 'POST',
            headers: { Authorization: 'Bearer ' + token },
            body: JSON.stringify({ name })
          });
          
          if (!catRes.ok) {
            const err = await catRes.json();
            throw new Error(err.detail || 'Failed to create category');
          }
          
          const catData = await catRes.json();
          const categoryId = catData.id;
          
          // Then upload the image
          const imageRes = await fetch(`/admin/categories/${categoryId}/image`, {
            method: 'POST',
            headers: { Authorization: 'Bearer ' + token },
            body: formData
          });
          
          if (imageRes.ok) {
            const imageData = await imageRes.json();
            imageUrl = imageData.image_url;
          }
        } else {
          // Create category without image
          const res = await fetch('/admin/categories', {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
            body: JSON.stringify({ name })
          });
          
          if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || 'Failed');
          }
        }

        showMessage('cat_msg', 'Category added successfully');
        catForm.reset();
        document.getElementById('cat_image_preview').style.display = 'none';
        loadCategories(); // Reload list
      } catch (e) {
        showMessage('cat_msg', e.message, 'error');
      } finally {
        btn.disabled = false;
      }
    });
  }

  // Event Listener: Create Subcategory
  if (subForm) {
    subForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      const btn = subForm.querySelector('button');
      btn.disabled = true;

      try {
        const catId = subSelect.value;
        const name = document.getElementById('sub_name').value;
        const imageFile = document.getElementById('sub_image').files[0];
        
        if (!catId) return showMessage('sub_msg', 'Select a category first', 'error');
        
        let imageUrl = null;
        
        // Upload image if provided
        if (imageFile) {
          const formData = new FormData();
          formData.append('file', imageFile);
          
          // First create the subcategory without image
          const subRes = await fetch(`/admin/categories/${catId}/subcategories`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
            body: JSON.stringify({ name, category_id: parseInt(catId) })
          });
          
          if (!subRes.ok) {
            const err = await subRes.json();
            throw new Error(err.detail || 'Failed to create subcategory');
          }
          
          const subData = await subRes.json();
          const subcategoryId = subData.id;
          
          // Then upload the image
          const imageRes = await fetch(`/admin/subcategories/${subcategoryId}/image`, {
            method: 'POST',
            headers: { Authorization: 'Bearer ' + token },
            body: formData
          });
          
          if (imageRes.ok) {
            const imageData = await imageRes.json();
            imageUrl = imageData.image_url;
          }
        } else {
          // Create subcategory without image
          const res = await fetch(`/admin/categories/${catId}/subcategories`, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
            body: JSON.stringify({ name, category_id: parseInt(catId) })
          });
          
          if (!res.ok) {
            const err = await res.json();
            throw new Error(err.detail || 'Failed');
          }
        }

        showMessage('sub_msg', 'Subcategory added successfully');
        subForm.reset();
        document.getElementById('sub_image_preview').style.display = 'none';
        loadCategories(); // Reload list
      } catch (e) {
        showMessage('sub_msg', e.message, 'error');
      } finally {
        btn.disabled = false;
      }
    });
  }

  // Add refresh button functionality if elements exist
  if (pendingRegs || recentRegs) {
    document.getElementById('refreshBtn')?.addEventListener('click', () => {
      loadCompanyRegistrations();
      if (document.getElementById('statTotalCompanies')) {
        loadDashboardStats();
      }
    });

    // If we have dashboard stat elements, load them
    if (document.getElementById('statTotalCompanies')) {
      loadDashboardStats();
    }
  }

  // Image preview functionality
  document.getElementById('cat_image')?.addEventListener('change', function(e) {
    const file = e.target.files[0];
    const preview = document.getElementById('cat_image_preview');
    const img = preview.querySelector('img');
    
    if (file) {
      const reader = new FileReader();
      reader.onload = function(e) {
        img.src = e.target.result;
        preview.style.display = 'block';
      };
      reader.readAsDataURL(file);
    } else {
      preview.style.display = 'none';
    }
  });

  document.getElementById('sub_image')?.addEventListener('change', function(e) {
    const file = e.target.files[0];
    const preview = document.getElementById('sub_image_preview');
    const img = preview.querySelector('img');
    
    if (file) {
      const reader = new FileReader();
      reader.onload = function(e) {
        img.src = e.target.result;
        preview.style.display = 'block';
      };
      reader.readAsDataURL(file);
    } else {
      preview.style.display = 'none';
    }
  });

  // --- EDIT MODAL FUNCTIONS ---

  // Open Category Edit Modal
  window.openEditCategoryModal = function(id, name, imageUrl) {
    document.getElementById('edit_category_id').value = id;
    document.getElementById('edit_category_name').value = name;
    
    // Handle image preview
    const currentImageDiv = document.getElementById('edit_category_current_image');
    const currentImg = currentImageDiv.querySelector('img');
    
    if (imageUrl) {
      currentImg.src = imageUrl;
      currentImageDiv.style.display = 'block';
    } else {
      currentImageDiv.style.display = 'none';
    }
    
    // Reset file input and preview
    document.getElementById('edit_category_image').value = '';
    document.getElementById('edit_category_image_preview').style.display = 'none';
    
    // Show modal
    document.getElementById('editCategoryModal').style.display = 'flex';
  };

  // Close Category Edit Modal
  window.closeEditCategoryModal = function() {
    document.getElementById('editCategoryModal').style.display = 'none';
    document.getElementById('edit_category_msg').className = 'message';
    document.getElementById('edit_category_msg').textContent = '';
  };

  // Open Subcategory Edit Modal
  window.openEditSubcategoryModal = function(id, name, imageUrl, categoryId) {
    document.getElementById('edit_subcategory_id').value = id;
    document.getElementById('edit_subcategory_name').value = name;
    
    // Handle image preview
    const currentImageDiv = document.getElementById('edit_subcategory_current_image');
    const currentImg = currentImageDiv.querySelector('img');
    
    if (imageUrl) {
      currentImg.src = imageUrl;
      currentImageDiv.style.display = 'block';
    } else {
      currentImageDiv.style.display = 'none';
    }
    
    // Reset file input and preview
    document.getElementById('edit_subcategory_image').value = '';
    document.getElementById('edit_subcategory_image_preview').style.display = 'none';
    
    // Show modal
    document.getElementById('editSubcategoryModal').style.display = 'flex';
  };

  // Close Subcategory Edit Modal
  window.closeEditSubcategoryModal = function() {
    document.getElementById('editSubcategoryModal').style.display = 'none';
    document.getElementById('edit_subcategory_msg').className = 'message';
    document.getElementById('edit_subcategory_msg').textContent = '';
  };

  // Delete Confirmation Functions
  window.confirmDeleteCategory = function(categoryId, categoryName) {
    const message = `Are you sure you want to delete the category "${categoryName}"?

⚠️ WARNING: This will also delete ALL subcategories under this category and cannot be undone.

Click OK to proceed or Cancel to abort.`;
    
    if (confirm(message)) {
      // Show loading state
      const deleteBtn = event?.target || document.querySelector(`button[onclick*="confirmDeleteCategory(${categoryId}"]`);
      if (deleteBtn) {
        const originalText = deleteBtn.innerHTML;
        deleteBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Deleting...';
        deleteBtn.disabled = true;
        
        deleteCategory(categoryId).finally(() => {
          deleteBtn.innerHTML = originalText;
          deleteBtn.disabled = false;
        });
      } else {
        deleteCategory(categoryId);
      }
    }
  };

  window.confirmDeleteSubcategory = function(subcategoryId, subcategoryName, categoryId) {
    const message = `Are you sure you want to delete the subcategory "${subcategoryName}"?

This action cannot be undone.

Click OK to proceed or Cancel to abort.`;
    
    if (confirm(message)) {
      // Show loading state
      const deleteBtn = event?.target || document.querySelector(`button[onclick*="confirmDeleteSubcategory(${subcategoryId}"]`);
      if (deleteBtn) {
        const originalText = deleteBtn.innerHTML;
        deleteBtn.innerHTML = '<i class="fas fa-spinner fa-spin"></i> Deleting...';
        deleteBtn.disabled = true;
        
        deleteSubcategory(subcategoryId, categoryId).finally(() => {
          deleteBtn.innerHTML = originalText;
          deleteBtn.disabled = false;
        });
      } else {
        deleteSubcategory(subcategoryId, categoryId);
      }
    }
  };

  // Delete API Functions
  async function deleteCategory(categoryId) {
    try {
      const res = await fetch(`/admin/categories/${categoryId}`, {
        method: 'DELETE',
        headers: { Authorization: 'Bearer ' + token }
      });
      
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to delete category');
      }
      
      showMessage('cat_msg', 'Category deleted successfully', 'success');
      setTimeout(() => {
        loadCategories(); // Refresh the list
      }, 1500);
      return Promise.resolve();
    } catch (e) {
      showMessage('cat_msg', e.message, 'error');
      return Promise.reject(e);
    }
  }

  async function deleteSubcategory(subcategoryId, categoryId) {
    try {
      const res = await fetch(`/admin/subcategories/${subcategoryId}`, {
        method: 'DELETE',
        headers: { Authorization: 'Bearer ' + token }
      });
      
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to delete subcategory');
      }
      
      showMessage('sub_msg', 'Subcategory deleted successfully', 'success');
      setTimeout(() => {
        loadCategories(); // Refresh the list
      }, 1500);
      return Promise.resolve();
    } catch (e) {
      showMessage('sub_msg', e.message, 'error');
      return Promise.reject(e);
    }
  }

  // Image preview for edit modals
  document.getElementById('edit_category_image')?.addEventListener('change', function(e) {
    const file = e.target.files[0];
    const preview = document.getElementById('edit_category_image_preview');
    const img = preview.querySelector('img');
    
    if (file) {
      const reader = new FileReader();
      reader.onload = function(e) {
        img.src = e.target.result;
        preview.style.display = 'block';
      };
      reader.readAsDataURL(file);
    } else {
      preview.style.display = 'none';
    }
  });

  document.getElementById('edit_subcategory_image')?.addEventListener('change', function(e) {
    const file = e.target.files[0];
    const preview = document.getElementById('edit_subcategory_image_preview');
    const img = preview.querySelector('img');
    
    if (file) {
      const reader = new FileReader();
      reader.onload = function(e) {
        img.src = e.target.result;
        preview.style.display = 'block';
      };
      reader.readAsDataURL(file);
    } else {
      preview.style.display = 'none';
    }
  });

  // Handle Edit Category Form Submission
  document.getElementById('editCategoryForm')?.addEventListener('submit', async function(e) {
    e.preventDefault();
    const btn = this.querySelector('button[type="submit"]');
    btn.disabled = true;

    try {
      const categoryId = document.getElementById('edit_category_id').value;
      const name = document.getElementById('edit_category_name').value;
      const imageFile = document.getElementById('edit_category_image').files[0];
      
      let imageUrl = null;
      
      // Update category name
      const updateData = { name: name };
      const res = await fetch(`/admin/categories/${categoryId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
        body: JSON.stringify(updateData)
      });
      
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to update category');
      }
      
      // Upload new image if provided
      if (imageFile) {
        const formData = new FormData();
        formData.append('file', imageFile);
        
        const imageRes = await fetch(`/admin/categories/${categoryId}/image`, {
          method: 'POST',
          headers: { Authorization: 'Bearer ' + token },
          body: formData
        });
        
        if (imageRes.ok) {
          const imageData = await imageRes.json();
          imageUrl = imageData.image_url;
        }
      }
      
      showMessage('edit_category_msg', 'Category updated successfully', 'success');
      setTimeout(() => {
        closeEditCategoryModal();
        loadCategories();
      }, 1500);
    } catch (e) {
      showMessage('edit_category_msg', e.message, 'error');
    } finally {
      btn.disabled = false;
    }
  });

  // Handle Edit Subcategory Form Submission
  document.getElementById('editSubcategoryForm')?.addEventListener('submit', async function(e) {
    e.preventDefault();
    const btn = this.querySelector('button[type="submit"]');
    btn.disabled = true;

    try {
      const subcategoryId = document.getElementById('edit_subcategory_id').value;
      const name = document.getElementById('edit_subcategory_name').value;
      const imageFile = document.getElementById('edit_subcategory_image').files[0];
      
      let imageUrl = null;
      
      // Update subcategory name
      const updateData = { name: name };
      const res = await fetch(`/admin/subcategories/${subcategoryId}`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json', Authorization: 'Bearer ' + token },
        body: JSON.stringify(updateData)
      });
      
      if (!res.ok) {
        const err = await res.json();
        throw new Error(err.detail || 'Failed to update subcategory');
      }
      
      // Upload new image if provided
      if (imageFile) {
        const formData = new FormData();
        formData.append('file', imageFile);
        
        const imageRes = await fetch(`/admin/subcategories/${subcategoryId}/image`, {
          method: 'POST',
          headers: { Authorization: 'Bearer ' + token },
          body: formData
        });
        
        if (imageRes.ok) {
          const imageData = await imageRes.json();
          imageUrl = imageData.image_url;
        }
      }
      
      showMessage('edit_subcategory_msg', 'Subcategory updated successfully', 'success');
      setTimeout(() => {
        closeEditSubcategoryModal();
        loadCategories();
      }, 1500);
    } catch (e) {
      showMessage('edit_subcategory_msg', e.message, 'error');
    } finally {
      btn.disabled = false;
    }
  });

  // --- FUNCTIONS ---

  async function loadDashboardStats() {
    try {
      const res = await fetch('/admin/dashboard-stats', {
        headers: { Authorization: 'Bearer ' + token }
      });
      if (!res.ok) throw new Error('Failed');
      const stats = await res.json();

      const elTotal = document.getElementById('statTotalCompanies');
      const elOffers = document.getElementById('statTotalOffers');
      const elReels = document.getElementById('statTotalReels');
      const elSubs = document.getElementById('statActiveSubs');

      if (elTotal) elTotal.textContent = stats.total_companies;
      if (elOffers) elOffers.textContent = stats.total_offers;
      if (elReels) elReels.textContent = stats.total_reels;
      if (elSubs) elSubs.textContent = stats.active_subscriptions;

      // Render category distribution "analytics"
      const catDistList = document.getElementById('catDistList');
      if (catDistList) {
        if (stats.category_distribution && stats.category_distribution.length > 0) {
          catDistList.innerHTML = stats.category_distribution.map(item => `
            <div class="item" style="border-left: 3px solid var(--primary);">
              <div class="item-info">
                <div class="item-name">${escapeHtml(item.name)}</div>
                <div class="item-details">${item.count} Active Offers</div>
              </div>
              <div style="width: 100px; height: 8px; background: var(--border-color); border-radius: 4px; overflow: hidden;">
                <div style="width: ${Math.min(100, (item.count / (stats.total_offers || 1)) * 100)}%; height: 100%; background: var(--primary);"></div>
              </div>
            </div>
          `).join('');
        } else {
          catDistList.innerHTML = '<p class="text-center text-muted">No category data available.</p>';
        }
      }
    } catch (e) {
      console.error('Error loading dashboard stats:', e);
    }
  }

  async function loadCompanyRegistrations() {
    // Get elements dynamically to ensure they exist
    const pendingRegs = document.getElementById('pendingRegs');
    const recentRegs = document.getElementById('recentRegs');

    if (!pendingRegs && !recentRegs) {
      console.log('Registration elements not found, skipping load');
      return;
    }

    // Load pending registrations (dynamic update)
    if (pendingRegs) {
      pendingRegs.innerHTML = '<p class="text-center text-muted p-2">Loading pending registrations...</p>';

      try {
        const res = await fetch('/admin/company-registrations?status_filter=pending', {
          headers: { Authorization: 'Bearer ' + token }
        });

        if (!res.ok) throw new Error(`Failed to load`);
        const data = await res.json();

        if (data.registrations && data.registrations.length === 0) {
          pendingRegs.innerHTML = '<p class="text-center text-muted">No pending registrations.</p>';
        } else if (data.registrations) {
          pendingRegs.innerHTML = '';
          data.registrations.slice(0, 5).forEach(reg => {
            const div = document.createElement('div');
            div.className = 'item';
            div.innerHTML = `
                <div class="item-info">
                  <div class="item-name">${escapeHtml(reg.company_name)}</div>
                  <div class="item-details">${escapeHtml(reg.contact_email)}</div>
                  <div class="item-details">${escapeHtml(reg.business_category)}</div>
                  <div class="item-details">${new Date(reg.submitted_at).toLocaleDateString()}</div>
                </div>
              `;
            pendingRegs.appendChild(div);
          });
        }
      } catch (fetchError) {
        pendingRegs.innerHTML = `<p class="text-center text-danger">Error: ${fetchError.message}</p>`;
      }
    }

    // Load recent registrations
    if (recentRegs) {
      recentRegs.innerHTML = '<p class="text-center text-muted p-2">Loading recent registrations...</p>';
      try {
        const res2 = await fetch('/admin/company-registrations', {
          headers: { Authorization: 'Bearer ' + token }
        });

        if (!res2.ok) throw new Error(`Failed to load`);
        const data2 = await res2.json();

        if (data2.registrations && data2.registrations.length === 0) {
          recentRegs.innerHTML = '<p class="text-center text-muted">No registrations found.</p>';
        } else if (data2.registrations) {
          recentRegs.innerHTML = '';
          data2.registrations.slice(0, 5).forEach(reg => {
            const div = document.createElement('div');
            div.className = 'item';
            const statusClass = reg.status === 'approved' ? 'status-active' : reg.status === 'rejected' ? 'text-danger' : 'status-pending';

            div.innerHTML = `
                <div class="item-info">
                  <div class="item-name">${escapeHtml(reg.company_name)}</div>
                  <div class="item-details">${escapeHtml(reg.contact_email)}</div>
                  <div class="item-details" style="display:flex; justify-content:space-between; align-items:center; margin-top:4px;">
                    <span>${new Date(reg.submitted_at).toLocaleDateString()}</span>
                    <span class="status-badge ${statusClass}">${reg.status}</span>
                  </div>
                </div>
              `;
            recentRegs.appendChild(div);
          });
        }
      } catch (fetchError) {
        recentRegs.innerHTML = `<p class="text-center text-danger">Error: ${fetchError.message}</p>`;
      }
    }
  }

  async function loadCategories() {
    try {
      const res = await fetch('/admin/categories', { headers: { Authorization: 'Bearer ' + token } });
      if (!res.ok) throw new Error();
      const cats = await res.json();

      catList.innerHTML = '';
      subSelect.innerHTML = '<option value="">-- Select Category --</option>';

      if (cats.length === 0) {
        catList.innerHTML = '<p class="text-center text-muted">No categories found.</p>';
        document.getElementById('categoryCount').textContent = '0';
        return;
      }

      // Update category count
      const totalSubcategories = cats.reduce((sum, cat) => sum + (cat.subcategories || []).length, 0);
      document.getElementById('categoryCount').textContent = `${cats.length} categories, ${totalSubcategories} subcategories`;

      cats.forEach(cat => {
        subSelect.add(new Option(cat.name, cat.id));

        // Create enhanced category card for grid layout
        const catHtml = `
          <div class="category-card" style="background: white; border-radius: 16px; border: 1px solid var(--border-color); box-shadow: 0 4px 12px rgba(0,0,0,0.05); overflow: hidden; transition: all 0.3s ease; display: flex; flex-direction: column; height: 100%;">
            <!-- Category Header -->
            <div style="padding: 20px; border-bottom: 1px solid rgba(0,0,0,0.05);">
              <div style="display: flex; align-items: flex-start; gap: 16px;">
                <div style="flex-shrink: 0; width: 60px; height: 60px; display: flex; align-items: center; justify-content: center;">
                  ${cat.image_url ? 
                    `<img src="${cat.image_url}" alt="${escapeHtml(cat.name)}" style="width: 100%; height: 100%; border-radius: 12px; object-fit: cover; border: 2px solid var(--border-color); box-shadow: 0 4px 8px rgba(0,0,0,0.1); transition: transform 0.2s;">` : 
                    `<div style="width: 100%; height: 100%; border-radius: 12px; background: linear-gradient(135deg, #f0f9ff 0%, #e0f2fe 100%); display: flex; flex-direction: column; align-items: center; justify-content: center; color: #0ea5e9; font-size: 10px; font-weight: 600; border: 2px dashed #7dd3fc; box-shadow: 0 2px 6px rgba(14, 165, 233, 0.1);">
                      <i class="fas fa-image" style="font-size: 16px; margin-bottom: 2px;"></i>
                      No Image
                    </div>`
                  }
                </div>
                
                <div style="flex: 1; min-width: 0;">
                  <div style="display: flex; justify-content: space-between; align-items: flex-start; margin-bottom: 12px;">
                    <h3 style="margin: 0; font-size: 1.2rem; font-weight: 700; color: var(--text-main);">${escapeHtml(cat.name)}</h3>
                    <div style="display: flex; gap: 6px;">
                      <button onclick="openEditCategoryModal(${cat.id}, '${escapeHtml(cat.name)}', '${cat.image_url || ''}')" 
                              style="background: var(--primary); color: white; border: none; border-radius: 6px; padding: 8px 12px; font-size: 0.8rem; font-weight: 500; cursor: pointer; display: flex; align-items: center; gap: 6px; transition: all 0.2s; box-shadow: 0 2px 4px rgba(0,0,0,0.1);">
                        <i class="fas fa-edit"></i>
                      </button>
                      <button onclick="confirmDeleteCategory(${cat.id}, '${escapeHtml(cat.name)}')" 
                              style="background: #ef4444; color: white; border: none; border-radius: 6px; padding: 8px 12px; font-size: 0.8rem; font-weight: 500; cursor: pointer; display: flex; align-items: center; gap: 6px; transition: all 0.2s; box-shadow: 0 2px 4px rgba(239, 68, 68, 0.2);">
                        <i class="fas fa-trash"></i>
                      </button>
                    </div>
                  </div>
                  
                  <div style="display: flex; align-items: center; gap: 12px; color: var(--text-muted); font-size: 0.85rem;">
                    <span style="display: flex; align-items: center; gap: 4px;">
                      <i class="fas fa-list"></i>
                      ${(cat.subcategories || []).length} subcategories
                    </span>
                  </div>
                </div>
              </div>
            </div>
            
            <!-- Subcategories Section -->
            <div style="flex: 1; padding: 0 20px 20px; overflow: hidden;">
              ${(cat.subcategories || []).length
                ? '<div style="max-height: 200px; overflow-y: auto; padding-right: 8px;">' +
                cat.subcategories.map(s => `
                  <div class="subcategory-item" style="display: flex; align-items: center; gap: 12px; padding: 12px; margin-bottom: 8px; background: #f8fafc; border-radius: 10px; border: 1px solid #e2e8f0; transition: all 0.2s;">
                    <div style="flex-shrink: 0; width: 40px; height: 40px; display: flex; align-items: center; justify-content: center;">
                      ${s.image_url ? 
                        `<img src="${s.image_url}" alt="${escapeHtml(s.name)}" style="width: 100%; height: 100%; border-radius: 8px; object-fit: cover; border: 1px solid #cbd5e1;">` : 
                        `<div style="width: 100%; height: 100%; border-radius: 8px; background: linear-gradient(135deg, #f1f5f9 0%, #e2e8f0 100%); display: flex; flex-direction: column; align-items: center; justify-content: center; color: #64748b; font-size: 8px; font-weight: 600; border: 1px dashed #cbd5e1;">
                          <i class="fas fa-image" style="font-size: 12px; margin-bottom: 1px;"></i>
                          No
                        </div>`
                      }
                    </div>
                    <div style="flex: 1; display: flex; justify-content: space-between; align-items: center; min-width: 0;">
                      <span style="font-weight: 500; color: var(--text-main); font-size: 0.95rem; overflow: hidden; text-overflow: ellipsis; white-space: nowrap;">${escapeHtml(s.name)}</span>
                      <div style="display: flex; gap: 4px; flex-shrink: 0;">
                        <button onclick="openEditSubcategoryModal(${s.id}, '${escapeHtml(s.name)}', '${s.image_url || ''}', ${cat.id})" 
                                style="background: #4b5563; color: white; border: none; border-radius: 4px; padding: 6px 10px; font-size: 0.75rem; font-weight: 500; cursor: pointer; display: flex; align-items: center; gap: 4px; transition: all 0.2s;">
                          <i class="fas fa-edit"></i>
                        </button>
                        <button onclick="confirmDeleteSubcategory(${s.id}, '${escapeHtml(s.name)}', ${cat.id})" 
                                style="background: #ef4444; color: white; border: none; border-radius: 4px; padding: 6px 10px; font-size: 0.75rem; font-weight: 500; cursor: pointer; display: flex; align-items: center; gap: 4px; transition: all 0.2s;">
                          <i class="fas fa-trash"></i>
                        </button>
                      </div>
                    </div>
                  </div>
                `).join('') +
                '</div>'
                : '<div style="padding: 20px; background: #f1f5f9; border-radius: 10px; border: 1px dashed #cbd5e1; text-align: center; color: #64748b; font-size: 0.85rem;">' +
                  '<i class="fas fa-folder-open" style="font-size: 20px; margin-bottom: 8px; display: block;"></i>' +
                  '<p style="margin: 0; font-weight: 500;">No subcategories</p>' +
                  '</div>'
              }
            </div>
          </div>
        `;
        
        catList.insertAdjacentHTML('beforeend', catHtml);
        
        // Add hover effects after inserting
        const categoryCard = catList.lastElementChild;
        const categoryImage = categoryCard?.querySelector('img');
        const subcategoryItems = categoryCard?.querySelectorAll('.subcategory-item');
        const editButtons = categoryCard?.querySelectorAll('button[onclick*="openEdit"]');
        
        // Category card hover effect
        if (categoryCard) {
          categoryCard.addEventListener('mouseenter', function() {
            this.style.transform = 'translateY(-4px)';
            this.style.boxShadow = '0 8px 24px rgba(0,0,0,0.08)';
          });
          
          categoryCard.addEventListener('mouseleave', function() {
            this.style.transform = 'translateY(0)';
            this.style.boxShadow = '0 4px 12px rgba(0,0,0,0.05)';
          });
        }
        
        // Image hover effect
        if (categoryImage) {
          categoryImage.addEventListener('mouseenter', function() {
            this.style.transform = 'scale(1.05)';
          });
          
          categoryImage.addEventListener('mouseleave', function() {
            this.style.transform = 'scale(1)';
          });
        }
        
        // Subcategory item hover effects
        if (subcategoryItems) {
          subcategoryItems.forEach(item => {
            item.addEventListener('mouseenter', function() {
              this.style.transform = 'translateX(4px)';
              this.style.boxShadow = '0 4px 12px rgba(0,0,0,0.08)';
              this.style.background = '#ffffff';
            });
            
            item.addEventListener('mouseleave', function() {
              this.style.transform = 'translateX(0)';
              this.style.boxShadow = '0 1px 3px rgba(0,0,0,0.05)';
              this.style.background = '#f8fafc';
            });
          });
        }
        
        // Edit button hover effects
        if (editButtons) {
          editButtons.forEach(button => {
            const isPrimary = button.style.background === 'var(--primary)' || button.style.background.includes('var(--primary)');
            
            button.addEventListener('mouseenter', function() {
              if (isPrimary) {
                this.style.background = '#2563eb';
                this.style.transform = 'translateY(-2px)';
                this.style.boxShadow = '0 4px 12px rgba(37, 99, 235, 0.3)';
              } else {
                this.style.background = '#374151';
                this.style.transform = 'translateY(-1px)';
                this.style.boxShadow = '0 4px 8px rgba(55, 65, 81, 0.2)';
              }
            });
            
            button.addEventListener('mouseleave', function() {
              if (isPrimary) {
                this.style.background = 'var(--primary)';
                this.style.transform = 'translateY(0)';
                this.style.boxShadow = '0 2px 6px rgba(0,0,0,0.1)';
              } else {
                this.style.background = '#4b5563';
                this.style.transform = 'translateY(0)';
                this.style.boxShadow = '0 2px 4px rgba(0,0,0,0.1)';
              }
            });
          });
        }
      });
    } catch (e) {
      catList.innerHTML = '<p class="text-center text-danger">Error loading categories.</p>';
    }
  }

  // New function to initialize dashboard charts
  async function initDashboardCharts() {
    try {
      const res = await fetch('/admin/analytics/combined-growth', {
        headers: { Authorization: 'Bearer ' + token }
      });
      
      if (!res.ok) throw new Error('Failed to load analytics data');
      const data = await res.json();

      const ctx = document.getElementById('growthChart')?.getContext('2d');
      if (!ctx) return;

      new Chart(ctx, {
        type: 'line',
        data: {
          labels: data.map(d => d.date.split('-').slice(1).join('/')),
          datasets: [
            {
              label: 'Offers Created',
              data: data.map(d => d.offers),
              borderColor: '#d4af37',
              backgroundColor: 'rgba(212, 175, 55, 0.1)',
              borderWidth: 3,
              tension: 0.4,
              fill: true,
              pointBackgroundColor: '#d4af37',
              pointBorderColor: '#fff',
              pointHoverRadius: 6
            },
            {
              label: 'Company Requests',
              data: data.map(d => d.requests),
              borderColor: '#3b82f6',
              backgroundColor: 'rgba(59, 130, 246, 0.1)',
              borderWidth: 3,
              tension: 0.4,
              fill: true,
              pointBackgroundColor: '#3b82f6',
              pointBorderColor: '#fff',
              pointHoverRadius: 6
            }
          ]
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          plugins: { 
            legend: { 
              display: true,
              position: 'top',
              labels: {
                color: '#334155',
                font: {
                  size: 12,
                  family: "'Inter', sans-serif"
                },
                padding: 20,
                usePointStyle: true,
                pointStyle: 'circle'
              }
            } 
          },
          scales: {
            y: { 
              beginAtZero: true, 
              grid: { color: 'rgba(0,0,0,0.05)' }, 
              ticks: { 
                stepSize: 1, 
                color: '#94a3b8',
                font: {
                  family: "'Inter', sans-serif"
                }
              },
              title: {
                display: true,
                text: 'Count',
                color: '#64748b',
                font: {
                  size: 12,
                  family: "'Inter', sans-serif",
                  weight: '500'
                }
              }
            },
            x: { 
              grid: { display: false }, 
              ticks: { 
                color: '#94a3b8',
                font: {
                  family: "'Inter', sans-serif"
                }
              },
              title: {
                display: true,
                text: 'Date',
                color: '#64748b',
                font: {
                  size: 12,
                  family: "'Inter', sans-serif",
                  weight: '500'
                }
              }
            }
          },
          interaction: {
            mode: 'index',
            intersect: false
          },
          hover: {
            mode: 'index',
            intersect: false
          }
        }
      });
    } catch (e) {
      console.error('Error loading chart data:', e);
    }
  }
});