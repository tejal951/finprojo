(function () {
  'use strict';

  const SECTION_CONFIG = {
    'project-showcase': {
      label: 'Project Showcase',
      fields: [
        ['title', 'Project Name', 'text', true],
        ['projectCode', 'Project ID', 'text', true],
        ['projectCategory', 'Project Category', 'select', true, ['Residential', 'Commercial', 'Industrial', 'Institutional', 'Hospitality']],
        ['location', 'Project Location', 'text', true],
        ['clientName', 'Client Name (Optional)', 'text'],
        ['description', 'Project Description', 'textarea'],
        ['detailedOverview', 'Detailed Project Overview', 'textarea'],
        ['architecturalStyle', 'Architectural Style', 'text'],
        ['imageUrl', 'Project Cover Image', 'image'],
        ['gallery', 'Project Gallery (one image URL per line)', 'gallery'],
        ['startDate', 'Project Start Date', 'date'],
        ['completionDate', 'Project Completion Date', 'date'],
        ['projectStatus', 'Project Status', 'select', false, ['Upcoming', 'Ongoing', 'Completed']],
        ['completionYear', 'Completion Year', 'number'],
        ['plotArea', 'Total Plot Area', 'text'],
        ['builtUpArea', 'Total Built-up Area', 'text'],
        ['numberOfFloors', 'Number of Floors', 'number'],
        ['buildingHeight', 'Building Height', 'text'],
        ['structuralSystem', 'Structural System', 'text'],
        ['constructionMaterials', 'Construction Materials', 'textarea'],
        ['designConcept', 'Design Concept', 'textarea'],
        ['sustainabilityFeatures', 'Sustainability Features', 'textarea'],
        ['featured', 'Featured Project', 'checkbox'],
        ['displayOrder', 'Display Order', 'number'],
        ['active', 'Active', 'checkbox']
      ]
    },
    'architectural-service': {
      label: 'Architectural Services',
      fields: [
        ['title', 'Service Name', 'text', true],
        ['serviceCategory', 'Service Category', 'text'],
        ['iconImage', 'Service Icon / Image', 'image'],
        ['description', 'Short Description', 'textarea'],
        ['detailedDescription', 'Detailed Description', 'textarea'],
        ['serviceFeatures', 'Service Features (one per line)', 'gallery'],
        ['deliverables', 'Deliverables (one per line)', 'gallery'],
        ['workflow', 'Process / Workflow', 'textarea'],
        ['duration', 'Estimated Project Duration', 'text'],
        ['imageUrl', 'Service Cover Image', 'image'],
        ['enquiryButtonText', 'Enquiry Button Text', 'text'],
        ['displayOrder', 'Display Order', 'number'],
        ['active', 'Active', 'checkbox']
      ]
    },
    'floor-plan': {
      label: '2D Floor Plans',
      fields: [
        ['title', 'Plan Title', 'text', true],
        ['projectRef', 'Associated Project', 'project'],
        ['propertyType', 'Property Type', 'text'],
        ['buildingType', 'Building Type', 'text'],
        ['floorType', 'Floor Type', 'text'],
        ['bedrooms', 'Number of Bedrooms', 'number'],
        ['bathrooms', 'Number of Bathrooms', 'number'],
        ['totalFloorArea', 'Total Floor Area', 'text'],
        ['roomDimensions', 'Room Dimensions', 'textarea'],
        ['kitchenArea', 'Kitchen Area', 'text'],
        ['livingRoomArea', 'Living Room Area', 'text'],
        ['balconyDetails', 'Balcony Details', 'textarea'],
        ['description', 'Floor Plan Description', 'textarea'],
        ['imageUrl', '2D Floor Plan Image', 'image'],
        ['planPdf', 'Floor Plan PDF', 'document'],
        ['cadFile', 'CAD / DWG File (Optional)', 'document'],
        ['displayOrder', 'Display Order', 'number'],
        ['active', 'Active', 'checkbox']
      ]
    },
    'visualization': {
      label: '3D Visualization',
      fields: [
        ['title', 'Visualization Title', 'text', true],
        ['projectRef', 'Associated Project', 'project'],
        ['visualizationCategory', 'Visualization Category', 'text'],
        ['designStyle', 'Design Style', 'text'],
        ['exteriorRenderImages', 'Exterior Render Images (one URL per line)', 'gallery'],
        ['interiorRenderImages', 'Interior Render Images (one URL per line)', 'gallery'],
        ['floorPlanImages', '3D Floor Plan Images (one URL per line)', 'gallery'],
        ['walkthroughVideoUrl', 'Walkthrough Video URL', 'url'],
        ['virtualTourUrl', 'Virtual Tour URL', 'url'],
        ['description', 'Visualization Description', 'textarea'],
        ['featured', 'Featured Visualization', 'checkbox'],
        ['displayOrder', 'Display Order', 'number'],
        ['active', 'Active', 'checkbox']
      ]
    },
    'interior-gallery': {
      label: 'Interior Design Gallery',
      fields: [
        ['title', 'Design Title', 'text', true],
        ['designCategory', 'Design Category', 'text'],
        ['projectRef', 'Associated Project', 'project'],
        ['designStyle', 'Design Style', 'text'],
        ['description', 'Design Description', 'textarea'],
        ['gallery', 'Image Gallery (one URL per line)', 'gallery'],
        ['imageUrl', 'Featured Image', 'image'],
        ['materials', 'Materials Used', 'textarea'],
        ['colourPalette', 'Colour Palette', 'text'],
        ['lightingDetails', 'Lighting Details', 'textarea'],
        ['furnitureDetails', 'Furniture Details', 'textarea'],
        ['beforeAfterImages', 'Before-and-After Images (one URL per line)', 'gallery'],
        ['featured', 'Featured Design', 'checkbox'],
        ['displayOrder', 'Display Order', 'number'],
        ['active', 'Active', 'checkbox']
      ]
    },
    'exterior-gallery': {
      label: 'Exterior Design Gallery',
      fields: [
        ['title', 'Design Title', 'text', true],
        ['designCategory', 'Design Category', 'text'],
        ['projectRef', 'Associated Project', 'project'],
        ['designStyle', 'Design Style', 'text'],
        ['description', 'Design Description', 'textarea'],
        ['gallery', 'Image Gallery (one URL per line)', 'gallery'],
        ['imageUrl', 'Featured Image', 'image'],
        ['materials', 'Materials Used', 'textarea'],
        ['colourPalette', 'Colour Palette', 'text'],
        ['lightingDetails', 'Lighting Details', 'textarea'],
        ['landscapingDetails', 'Landscaping Details', 'textarea'],
        ['beforeAfterImages', 'Before-and-After Images (one URL per line)', 'gallery'],
        ['featured', 'Featured Design', 'checkbox'],
        ['displayOrder', 'Display Order', 'number'],
        ['active', 'Active', 'checkbox']
      ]
    },
    'document': {
      label: 'Drawings & Documents',
      fields: [
        ['title', 'Document Title', 'text', true],
        ['projectRef', 'Associated Project', 'project'],
        ['documentCategory', 'Document Category', 'select', true, ['Site Plan', 'Floor Plan', 'Elevation Drawing', 'Section Drawing', 'Structural Drawing', 'Electrical Layout', 'Plumbing Layout', 'Landscape Plan', 'Project Brochure', 'Technical Specification']],
        ['documentFile', 'File Upload (PDF / DWG / DXF, max 18 MB)', 'document'],
        ['description', 'Document Description', 'textarea'],
        ['documentVisibility', 'Visibility', 'select', true, ['private', 'public']],
        ['allowDownload', 'Allow Download', 'checkbox'],
        ['approved', 'Approved for Public Access', 'checkbox'],
        ['displayOrder', 'Display Order', 'number'],
        ['active', 'Active', 'checkbox']
      ]
    },
    'progress-update': {
      label: 'Construction Progress',
      fields: [
        ['projectRef', 'Associated Project', 'project', true],
        ['currentStage', 'Current Construction Stage', 'select', true, ['Planning', 'Foundation', 'Structural Work', 'Brickwork', 'Roofing', 'Electrical & Plumbing', 'Interior Work', 'Finishing', 'Completed']],
        ['progressPercentage', 'Progress Percentage', 'number'],
        ['title', 'Project Update Title', 'text', true],
        ['description', 'Progress Description', 'textarea'],
        ['progressImages', 'Progress Images (one URL per line)', 'gallery'],
        ['updateDate', 'Update Date', 'date'],
        ['expectedCompletionDate', 'Expected Completion Date', 'date'],
        ['projectStatus', 'Project Status', 'select', false, ['Upcoming', 'Ongoing', 'Completed']],
        ['displayOrder', 'Display Order', 'number'],
        ['active', 'Active', 'checkbox']
      ]
    },
    'consultation': {
      label: 'Consultation Management',
      fields: [
        ['title', 'Consultation Title', 'text', true],
        ['consultationCategory', 'Consultation Category', 'text'],
        ['description', 'Short Description', 'textarea'],
        ['imageUrl', 'Consultation Image / Icon', 'image'],
        ['consultationFeatures', 'Consultation Features (one per line)', 'gallery'],
        ['enquiryButtonText', 'Enquiry Button Text', 'text'],
        ['consultationFormFields', 'Consultation Form Fields (one per line)', 'gallery'],
        ['displayOrder', 'Display Order', 'number'],
        ['active', 'Active', 'checkbox']
      ]
    },
    'team-member': {
      label: 'Architect & Design Team',
      fields: [
        ['title', 'Architect / Team Member Name', 'text', true],
        ['designation', 'Designation', 'text'],
        ['imageUrl', 'Profile Image', 'image'],
        ['biography', 'Professional Biography', 'textarea'],
        ['specialization', 'Specialization', 'text'],
        ['experience', 'Experience', 'text'],
        ['qualification', 'Qualification', 'text'],
        ['portfolioLink', 'Portfolio Link', 'url'],
        ['displayOrder', 'Display Order', 'number'],
        ['active', 'Active', 'checkbox']
      ]
    }
  };

  const state = {
    entries: [],
    enquiries: [],
    selectedSection: '',
    editing: null
  };
  const $ = (selector) => document.querySelector(selector);
  const byId = (id) => document.getElementById(id);
  const esc = (value) => String(value == null ? '' : value)
    .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;').replace(/'/g, '&#39;');

  function adminFetch(url, options) {
    const headers = window.FinPropAdminSession && window.FinPropAdminSession.authHeaders
      ? window.FinPropAdminSession.authHeaders()
      : { 'Content-Type': 'application/json' };
    const opts = Object.assign({ credentials: 'include' }, options || {});
    opts.headers = Object.assign({}, headers, opts.headers || {});
    return fetch(url, opts);
  }

  async function responseData(response) {
    const data = await response.json().catch(() => ({}));
    if (!response.ok || data.success === false) {
      throw new Error(data.message || `Request failed (${response.status}).`);
    }
    return data;
  }

  function sectionOf(item) {
    const details = item && item.details && typeof item.details === 'object' ? item.details : {};
    return details.contentSection || 'project-showcase';
  }

  function statusOf(item) {
    const details = item && item.details && typeof item.details === 'object' ? item.details : {};
    return details.publicationStatus || (item.visible ? 'published' : 'draft');
  }

  function activeOf(item) {
    return !(item && item.details && item.details.active === false);
  }

  function ordered(items) {
    return items.slice().sort((a, b) => {
      const aOrder = Number(a.details && a.details.displayOrder) || 0;
      const bOrder = Number(b.details && b.details.displayOrder) || 0;
      return aOrder - bOrder || String(b.updated_at || b.created_at || '').localeCompare(String(a.updated_at || a.created_at || ''));
    });
  }

  async function loadData() {
    const [contentResponse, enquiryResponse] = await Promise.all([
      adminFetch('/api/admin/architecture/content'),
      adminFetch('/api/submissions?page=architecture')
    ]);
    const content = await responseData(contentResponse);
    const enquiries = await responseData(enquiryResponse);
    state.entries = Array.isArray(content.items) ? content.items : [];
    state.enquiries = Array.isArray(enquiries.submissions) ? enquiries.submissions : [];
    renderDashboard();
    if (state.selectedSection) renderEntries();
  }

  function renderDashboard() {
    const grid = byId('architectureDashboardCards');
    if (!grid) return;
    const cards = Object.keys(SECTION_CONFIG).map((section) => {
      const config = SECTION_CONFIG[section];
      const items = state.entries.filter(item => sectionOf(item) === section);
      const published = items.filter(item => statusOf(item) === 'published').length;
      const drafts = items.filter(item => statusOf(item) === 'draft').length;
      const inactive = items.filter(item => !activeOf(item)).length;
      return `<article class="arch-cms-card">
        <div class="arch-cms-card-heading"><span>${esc(config.label)}</span><strong>${items.length}</strong></div>
        <div class="arch-cms-stats"><span>Published <b>${published}</b></span><span>Draft <b>${drafts}</b></span><span>Inactive <b>${inactive}</b></span></div>
        <div class="arch-cms-card-actions">
          <button type="button" class="btn-primary" data-architecture-add="${esc(section)}">Add New</button>
          <button type="button" class="btn-secondary" data-architecture-open="${esc(section)}">Manage Entries</button>
        </div>
      </article>`;
    });
    cards.push(`<article class="arch-cms-card">
      <div class="arch-cms-card-heading"><span>Architecture Enquiries</span><strong>${state.enquiries.length}</strong></div>
      <div class="arch-cms-stats"><span>New <b>${state.enquiries.filter(item => item.status === 'New').length}</b></span><span>Assigned <b>${state.enquiries.filter(item => item.assigned_to).length}</b></span><span>Open <b>${state.enquiries.filter(item => !['Closed', 'Completed'].includes(item.status)).length}</b></span></div>
      <div class="arch-cms-card-actions"><button type="button" class="btn-secondary" data-architecture-enquiries>View Enquiries</button></div>
    </article>`);
    grid.innerHTML = cards.join('');
  }

  function renderEntries() {
    const section = state.selectedSection;
    const config = SECTION_CONFIG[section];
    if (!config) return;
    const manager = byId('architectureSectionManager');
    const table = byId('architectureEntriesTableBody');
    const query = (byId('architectureEntrySearch').value || '').trim().toLowerCase();
    const entries = ordered(state.entries.filter(item => sectionOf(item) === section))
      .filter(item => !query || [item.title, item.type, item.description].some(value => String(value || '').toLowerCase().includes(query)));

    manager.hidden = false;
    byId('architectureSectionTitle').textContent = config.label;
    byId('architectureSectionCounts').textContent = `${entries.length} entr${entries.length === 1 ? 'y' : 'ies'}`;
    byId('architectureAddEntryBtn').textContent = `Add ${config.label.replace(/s$/, '')}`;
    table.innerHTML = entries.length ? entries.map(item => {
      const status = statusOf(item);
      const active = activeOf(item);
      const updated = String(item.updated_at || item.created_at || '').split(/[ T]/)[0] || '—';
      const pendingApproval = section === 'document' && status === 'published' && !item.visible;
      return `<tr>
        <td><strong>${esc(item.title || 'Untitled')}</strong>${pendingApproval ? '<small class="arch-pending-approval">Pending public approval</small>' : ''}</td>
        <td><span class="service-tag ${status === 'published' ? 'visibility-live' : 'visibility-hidden'}">${esc(status)}</span></td>
        <td>${active ? 'Active' : 'Inactive'}</td>
        <td>${esc((item.details && item.details.displayOrder) || 0)}</td>
        <td>${esc(updated)}</td>
        <td><div class="action-btns">
          <button type="button" class="btn-action edit" data-architecture-preview="${esc(item.id)}">Preview</button>
          <button type="button" class="btn-action edit" data-architecture-edit="${esc(item.id)}">Edit</button>
          ${status === 'published'
            ? `<button type="button" class="btn-action edit" data-architecture-status="${esc(item.id)}" data-status="draft">Draft</button>`
            : `<button type="button" class="btn-action edit" data-architecture-status="${esc(item.id)}" data-status="published">Publish</button>`}
          <button type="button" class="btn-action delete" data-architecture-delete="${esc(item.id)}">Delete</button>
        </div></td>
      </tr>`;
    }).join('') : `<tr><td colspan="6" class="empty-state"><h4>No ${esc(config.label.toLowerCase())} entries yet</h4><p>Add an entry here to publish it only in its matching Architecture section.</p></td></tr>`;
  }

  function projectOptions(selected) {
    const projects = state.entries.filter(item => sectionOf(item) === 'project-showcase');
    return `<option value="">Not linked to a project</option>${projects.map(item =>
      `<option value="${esc(item.id)}" ${item.id === selected ? 'selected' : ''}>${esc(item.details && item.details.projectCode ? item.details.projectCode + ' — ' : '')}${esc(item.title)}</option>`
    ).join('')}`;
  }

  function fieldValue(item, key) {
    if (key === 'title' || key === 'description' || key === 'imageUrl' || key === 'subtitle') return item[key] || '';
    return item.details && item.details[key] != null ? item.details[key] : '';
  }

  function renderField(field, item) {
    const [key, label, type, required, options] = field;
    const id = `architectureField-${key}`;
    const value = fieldValue(item || {}, key);
    const requiredAttr = required ? ' required' : '';
    if (type === 'checkbox') {
      const checked = value === true || (!item && ['active', 'allowDownload'].includes(key));
      return `<label class="arch-cms-checkbox" for="${id}"><input id="${id}" data-arch-field="${esc(key)}" type="checkbox" ${checked ? 'checked' : ''}><span>${esc(label)}</span></label>`;
    }
    if (type === 'select' || type === 'project') {
      const choices = type === 'project'
        ? projectOptions(value)
        : `<option value="">Select ${esc(label.toLowerCase())}</option>${(options || []).map(option => `<option value="${esc(option)}" ${option === value ? 'selected' : ''}>${esc(option)}</option>`).join('')}`;
      return `<div class="form-group"><label class="form-label" for="${id}">${esc(label)}${required ? ' *' : ''}</label><select class="form-control" id="${id}" data-arch-field="${esc(key)}"${requiredAttr}>${choices}</select></div>`;
    }
    if (type === 'image') {
      return `<div class="form-group"><label class="form-label" for="${id}">${esc(label)}</label><input class="form-control" id="${id}" data-arch-field="${esc(key)}" type="url" value="${esc(value)}" placeholder="https://... or images/listings/..."><input class="form-control arch-file-input" type="file" accept="image/jpeg,image/png,image/webp,image/gif" data-arch-upload="${esc(key)}"><small class="form-help">Upload an image or enter an existing image URL.</small></div>`;
    }
    if (type === 'gallery') {
      const lines = Array.isArray(value) ? value.join('\n') : value;
      return `<div class="form-group"><label class="form-label" for="${id}">${esc(label)}</label><textarea class="form-control" id="${id}" data-arch-field="${esc(key)}" rows="3" placeholder="Paste one URL per line">${esc(lines || '')}</textarea><input class="form-control arch-file-input" type="file" accept="image/jpeg,image/png,image/webp,image/gif" multiple data-arch-upload="${esc(key)}"><small class="form-help">You can upload multiple images; uploaded paths are added to the gallery.</small></div>`;
    }
    if (type === 'document') {
      const fileId = item && item.details ? item.details[`${key}Id`] : '';
      const fileName = item && item.details ? item.details[`${key}Name`] : '';
      const download = fileId ? `<a href="/api/architecture/documents/${encodeURIComponent(fileId)}/download" target="_blank" rel="noopener">Download current file: ${esc(fileName || 'document')}</a>` : 'No file uploaded.';
      return `<div class="form-group"><label class="form-label" for="${id}">${esc(label)}</label><p class="form-help">${download}</p><input class="form-control arch-file-input" id="${id}" type="file" accept=".pdf,.dwg,.dxf,application/pdf"><small class="form-help">Files are stored privately and served through an access-checked download endpoint.</small></div>`;
    }
    if (type === 'textarea') {
      return `<div class="form-group"><label class="form-label" for="${id}">${esc(label)}${required ? ' *' : ''}</label><textarea class="form-control" id="${id}" data-arch-field="${esc(key)}" rows="3"${requiredAttr}>${esc(value)}</textarea></div>`;
    }
    const inputType = ['number', 'date', 'url'].includes(type) ? type : 'text';
    const step = type === 'number' && key === 'progressPercentage' ? ' step="1" min="0" max="100"' : '';
    return `<div class="form-group"><label class="form-label" for="${id}">${esc(label)}${required ? ' *' : ''}</label><input class="form-control" id="${id}" data-arch-field="${esc(key)}" type="${inputType}" value="${esc(value)}"${step}${requiredAttr}></div>`;
  }

  function openEditor(section, item) {
    if (!SECTION_CONFIG[section]) return;
    state.editing = item || null;
    const config = SECTION_CONFIG[section];
    byId('architectureContentTitle').textContent = `${item ? 'Edit' : 'Add'} ${config.label.replace(/s$/, '')}`;
    byId('architectureContentId').value = item ? item.id : '';
    byId('architectureContentSection').value = section;
    byId('architecturePublicationStatus').value = item ? statusOf(item) : 'draft';
    byId('architectureDocumentApprovalHint').hidden = section !== 'document';
    byId('architectureContentFields').innerHTML = config.fields.map(field => renderField(field, item)).join('');
    byId('architectureContentModal').classList.add('open');
  }

  function closeEditor() {
    byId('architectureContentModal').classList.remove('open');
    state.editing = null;
  }

  function readFile(file) {
    return new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(reader.result);
      reader.onerror = () => reject(new Error('Could not read the selected file.'));
      reader.readAsDataURL(file);
    });
  }

  async function uploadFile(file, documentUpload) {
    if (file.size > 18 * 1024 * 1024) throw new Error('Each uploaded file must be 18 MB or smaller.');
    const data = await readFile(file);
    const response = await adminFetch(
      documentUpload ? '/api/admin/architecture/documents' : '/api/admin/upload',
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ filename: file.name, data })
      }
    );
    return responseData(response);
  }

  async function collectFields(section, item) {
    const details = Object.assign({}, item && item.details ? item.details : {});
    details.contentSection = section;
    let title = item ? item.title || '' : '';
    let description = item ? item.description || '' : '';
    let imageUrl = item ? item.imageUrl || '' : '';
    let location = item ? item.location || '' : '';
    const fields = SECTION_CONFIG[section].fields;

    for (const [key, , type] of fields) {
      const element = byId(`architectureField-${key}`);
      if (type === 'document') {
        const file = element && element.files && element.files[0];
        if (file) {
          const uploaded = await uploadFile(file, true);
          details[`${key}Id`] = uploaded.document.id;
          details[`${key}Name`] = uploaded.document.name;
          details[`${key}Extension`] = uploaded.document.extension;
        }
        continue;
      }
      if (type === 'image' || type === 'gallery') {
        const upload = document.querySelector(`[data-arch-upload="${key}"]`);
        const selectedFiles = upload && upload.files ? Array.from(upload.files) : [];
        const uploadedPaths = [];
        for (const file of selectedFiles) {
          const uploaded = await uploadFile(file, false);
          uploadedPaths.push(uploaded.path);
        }
        const rawValue = element ? element.value.trim() : '';
        const values = rawValue.split(/\r?\n/).map(value => value.trim()).filter(Boolean).concat(uploadedPaths);
        if (key === 'title') title = rawValue;
        else if (key === 'description') description = rawValue;
        else if (key === 'imageUrl') imageUrl = rawValue || uploadedPaths[0] || '';
        else if (key === 'location') location = rawValue;
        else details[key] = type === 'gallery' ? values : (rawValue || uploadedPaths[0] || '');
        continue;
      }
      if (!element) continue;
      let value;
      if (type === 'checkbox') value = element.checked;
      else if (type === 'number') value = element.value.trim() === '' ? '' : Number(element.value);
      else value = element.value.trim();

      if (key === 'title') title = value;
      else if (key === 'description') description = value;
      else if (key === 'imageUrl') imageUrl = value;
      else if (key === 'location') location = value;
      else details[key] = value;
    }

    details.publicationStatus = byId('architecturePublicationStatus').value;
    details.active = details.active !== false;
    details.displayOrder = Number.isSafeInteger(details.displayOrder) ? details.displayOrder : 0;
    return {
      id: item ? item.id : undefined,
      page: 'architecture',
      type: section,
      title: String(title || '').trim(),
      subtitle: '',
      location,
      badge: details.featured ? 'Featured' : '',
      description: String(description || '').trim(),
      specs: '',
      imageUrl,
      details,
      visible: details.publicationStatus === 'published',
      updated_at: new Date().toISOString()
    };
  }

  async function save(status) {
    const form = byId('architectureContentForm');
    if (!form.reportValidity()) return;
    byId('architecturePublicationStatus').value = status;
    const saveButtons = form.querySelectorAll('button[type="submit"], #architectureSaveDraftBtn');
    saveButtons.forEach(button => { button.disabled = true; });
    try {
      const item = await collectFields(byId('architectureContentSection').value, state.editing);
      if (!item.title) throw new Error('Enter a title before saving.');
      const response = await adminFetch('/api/admin/architecture/content', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(item)
      });
      await responseData(response);
      closeEditor();
      await loadData();
      window.FinPropAdmin.showToast(status === 'published' ? 'Architecture content published.' : status === 'archived' ? 'Architecture content archived.' : 'Architecture draft saved.');
    } catch (error) {
      window.FinPropAdmin.showToast(error.message || 'Could not save this Architecture entry.');
    } finally {
      saveButtons.forEach(button => { button.disabled = false; });
    }
  }

  function preview(item) {
    const section = sectionOf(item);
    const details = item.details || {};
    const body = byId('architecturePreviewBody');
    const image = item.imageUrl ? `<img class="arch-preview-image" src="${esc(item.imageUrl)}" alt="${esc(item.title)}">` : '';
    const rows = Object.entries(details)
      .filter(([key, value]) => !['contentSection'].includes(key) && value !== '' && value != null && typeof value !== 'object')
      .map(([key, value]) => `<div class="arch-preview-row"><strong>${esc(key.replace(/([A-Z])/g, ' $1'))}</strong><span>${esc(value)}</span></div>`)
      .join('');
    body.innerHTML = `${image}<p class="arch-preview-kicker">${esc(SECTION_CONFIG[section] ? SECTION_CONFIG[section].label : 'Architecture')}</p><h2>${esc(item.title)}</h2><p>${esc(item.description || '')}</p>${rows}`;
    byId('architecturePreviewTitle').textContent = item.title || 'Preview Architecture Entry';
    byId('architecturePreviewModal').classList.add('open');
  }

  async function updateStatus(item, status) {
    const updated = Object.assign({}, item, {
      details: Object.assign({}, item.details || {}, { publicationStatus: status }),
      visible: status === 'published',
      updated_at: new Date().toISOString()
    });
    try {
      const response = await adminFetch('/api/admin/architecture/content', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(updated)
      });
      await responseData(response);
      await loadData();
      window.FinPropAdmin.showToast(status === 'published' ? 'Architecture entry published.' : 'Architecture entry moved to Draft.');
    } catch (error) {
      window.FinPropAdmin.showToast(error.message || 'Could not update publication status.');
    }
  }

  async function deleteItem(item) {
    if (!window.confirm(`Delete "${item.title || 'this entry'}"? This cannot be undone.`)) return;
    try {
      const response = await adminFetch('/api/admin/architecture/content/delete', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ ids: [item.id] })
      });
      await responseData(response);
      await loadData();
      window.FinPropAdmin.showToast('Architecture entry deleted.');
    } catch (error) {
      window.FinPropAdmin.showToast(error.message || 'Could not delete the Architecture entry.');
    }
  }

  function openAdd(section) {
    openEditor(section, null);
  }

  function openEdit(id) {
    const item = state.entries.find(entry => entry.id === id);
    if (item) openEditor(sectionOf(item), item);
  }

  function activateEnquiries() {
    const tab = document.querySelector('#subtabs-architecture [data-view="submissions"]');
    if (tab) tab.click();
  }

  function bindEvents() {
    const grid = byId('architectureDashboardCards');
    grid.addEventListener('click', (event) => {
      const add = event.target.closest('[data-architecture-add]');
      if (add) return openAdd(add.dataset.architectureAdd);
      const open = event.target.closest('[data-architecture-open]');
      if (open) {
        state.selectedSection = open.dataset.architectureOpen;
        renderEntries();
        byId('architectureSectionManager').scrollIntoView({ behavior: 'smooth', block: 'start' });
        return;
      }
      if (event.target.closest('[data-architecture-enquiries]')) activateEnquiries();
    });
    byId('architectureAddEntryBtn').addEventListener('click', () => openAdd(state.selectedSection));
    byId('architectureBackBtn').addEventListener('click', () => {
      state.selectedSection = '';
      byId('architectureSectionManager').hidden = true;
    });
    byId('architectureEntrySearch').addEventListener('input', renderEntries);
    byId('architectureEntriesTableBody').addEventListener('click', (event) => {
      const row = event.target.closest('tr');
      if (!row) return;
      const id = row.querySelector('[data-architecture-edit], [data-architecture-preview], [data-architecture-status], [data-architecture-delete]');
      const item = id && state.entries.find(entry => entry.id === id.dataset.architectureEdit
        || entry.id === id.dataset.architecturePreview
        || entry.id === id.dataset.architectureStatus
        || entry.id === id.dataset.architectureDelete);
      if (!item) return;
      if (event.target.closest('[data-architecture-edit]')) openEdit(item.id);
      else if (event.target.closest('[data-architecture-preview]')) preview(item);
      else if (event.target.closest('[data-architecture-status]')) updateStatus(item, event.target.closest('[data-architecture-status]').dataset.status);
      else if (event.target.closest('[data-architecture-delete]')) deleteItem(item);
    });
    byId('architectureContentForm').addEventListener('submit', (event) => {
      event.preventDefault();
      save('published');
    });
    byId('architectureSaveDraftBtn').addEventListener('click', () => save('draft'));
    document.querySelectorAll('[data-architecture-close]').forEach(button => button.addEventListener('click', closeEditor));
    document.querySelectorAll('[data-architecture-preview-close]').forEach(button => button.addEventListener('click', () => byId('architecturePreviewModal').classList.remove('open')));
  }

  async function init() {
    const session = window.FinPropAdminSession && window.FinPropAdminSession.load();
    if (!session || !['architecture', 'super_admin'].includes(session.role)) return;
    bindEvents();
    try {
      await loadData();
    } catch (error) {
      window.FinPropAdmin.showToast(error.message || 'Could not load Architecture content.');
    }
  }

  window.FinPropArchitectureAdmin = { openAdd };
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init);
  else init();
})();
