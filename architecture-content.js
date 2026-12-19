(function () {
  'use strict';

  const sections = {
    'project-showcase': ['archProjectsSection', 'archProjectCards'],
    'architectural-service': [null, 'archServiceCards'],
    'floor-plan': ['archFloorPlansSection', 'archFloorPlanCards'],
    visualization: ['archVisualizationsSection', 'archVisualizationCards'],
    'interior-gallery': ['archInteriorGallerySection', 'archInteriorGalleryCards'],
    'exterior-gallery': ['archExteriorGallerySection', 'archExteriorGalleryCards'],
    document: ['archDocumentsSection', 'archDocumentCards'],
    'progress-update': ['archProgressSection', 'archProgressCards'],
    consultation: ['archConsultationsSection', 'archConsultationCards'],
    'team-member': ['archTeamSection', 'archTeamCards']
  };

  function safeUrl(value) {
    if (!value) return '';
    try {
      const url = new URL(String(value), window.location.href);
      return ['http:', 'https:'].includes(url.protocol) ? url.href : '';
    } catch (error) {
      return '';
    }
  }

  function values(value) {
    if (Array.isArray(value)) return value.map(item => String(item || '').trim()).filter(Boolean);
    if (typeof value !== 'string') return [];
    return value.split(/\r?\n/).map(item => item.trim()).filter(Boolean);
  }

  function text(parent, tag, value, className) {
    if (value == null || value === '') return null;
    const node = document.createElement(tag);
    node.textContent = String(value);
    if (className) node.className = className;
    parent.appendChild(node);
    return node;
  }

  function cardFor(item) {
    const card = document.createElement('article');
    card.className = 'arch-public-card';
    const imageUrl = safeUrl(item.imageUrl);
    if (imageUrl) {
      const image = document.createElement('img');
      image.className = 'arch-public-card-media';
      image.src = imageUrl;
      image.alt = item.title || 'Architecture project';
      image.loading = 'lazy';
      card.appendChild(image);
    }
    const body = document.createElement('div');
    body.className = 'arch-public-card-body';
    if (item.badge) text(body, 'div', item.badge, 'arch-public-meta');
    text(body, 'h3', item.title || 'Architecture project');
    if (item.description) text(body, 'p', item.description);
    card.appendChild(body);
    return { card, body };
  }

  function detailsList(body, pairs) {
    const filled = pairs.filter(([, value]) => value != null && value !== '');
    if (!filled.length) return;
    const list = document.createElement('dl');
    filled.forEach(([label, value]) => {
      text(list, 'dt', label);
      text(list, 'dd', value);
    });
    body.appendChild(list);
  }

  function imageGallery(body, list) {
    const images = values(list).map(safeUrl).filter(Boolean);
    if (!images.length) return;
    const gallery = document.createElement('div');
    gallery.className = 'arch-public-gallery';
    images.forEach((url, index) => {
      const image = document.createElement('img');
      image.src = url;
      image.alt = `Project gallery image ${index + 1}`;
      image.loading = 'lazy';
      gallery.appendChild(image);
    });
    body.appendChild(gallery);
  }

  function addLink(parent, href, label) {
    const url = safeUrl(href);
    if (!url) return;
    const link = document.createElement('a');
    link.href = url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    link.textContent = label;
    parent.appendChild(link);
  }

  function downloadLink(parent, id, label) {
    if (!id) return;
    const link = document.createElement('a');
    link.href = `/api/architecture/documents/${encodeURIComponent(id)}/download`;
    link.textContent = label;
    parent.appendChild(link);
  }

  function renderProject(item, projects) {
    const details = item.details || {};
    const { card, body } = cardFor(item);
    detailsList(body, [
      ['Project ID', details.projectCode],
      ['Category', details.projectCategory],
      ['Location', item.location],
      ['Architectural style', details.architecturalStyle],
      ['Status', details.projectStatus],
      ['Completion year', details.completionYear],
      ['Plot area', details.plotArea],
      ['Built-up area', details.builtUpArea],
      ['Floors', details.numberOfFloors],
      ['Building height', details.buildingHeight],
      ['Structural system', details.structuralSystem]
    ]);
    text(body, 'p', details.detailedOverview);
    text(body, 'p', details.designConcept);
    text(body, 'p', details.sustainabilityFeatures);
    imageGallery(body, details.gallery);
    return card;
  }

  function renderService(item) {
    const details = item.details || {};
    const { card, body } = cardFor(item);
    text(body, 'p', details.detailedDescription);
    detailsList(body, [['Category', details.serviceCategory], ['Estimated duration', details.duration]]);
    listBlock(body, 'Features', details.serviceFeatures);
    listBlock(body, 'Deliverables', details.deliverables);
    if (details.workflow) text(body, 'p', details.workflow);
    enquiryButton(body, item.title, details.enquiryButtonText);
    return card;
  }

  function listBlock(parent, title, list) {
    const entries = values(list);
    if (!entries.length) return;
    text(parent, 'h4', title);
    const ul = document.createElement('ul');
    entries.forEach(entry => text(ul, 'li', entry));
    parent.appendChild(ul);
  }

  function enquiryButton(parent, title, label) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'learn-more';
    button.textContent = label || 'Request a Consultation';
    button.addEventListener('click', () => {
      if (typeof window.openQuoteFor === 'function') window.openQuoteFor(title);
    });
    parent.appendChild(button);
  }

  function renderFloorPlan(item) {
    const details = item.details || {};
    const { card, body } = cardFor(item);
    detailsList(body, [
      ['Project', details.projectName],
      ['Property type', details.propertyType],
      ['Building type', details.buildingType],
      ['Floor type', details.floorType],
      ['Bedrooms', details.bedrooms],
      ['Bathrooms', details.bathrooms],
      ['Floor area', details.totalFloorArea],
      ['Room dimensions', details.roomDimensions],
      ['Kitchen area', details.kitchenArea],
      ['Living room area', details.livingRoomArea],
      ['Balcony', details.balconyDetails]
    ]);
    const links = document.createElement('div');
    links.className = 'arch-public-links';
    downloadLink(links, details.planPdfId, 'Download floor plan PDF');
    downloadLink(links, details.cadFileId, 'Download CAD / DWG');
    if (links.childNodes.length) body.appendChild(links);
    return card;
  }

  function renderVisualization(item) {
    const details = item.details || {};
    const { card, body } = cardFor(item);
    detailsList(body, [['Category', details.visualizationCategory], ['Design style', details.designStyle]]);
    imageGallery(body, [
      ...values(details.exteriorRenderImages),
      ...values(details.interiorRenderImages),
      ...values(details.floorPlanImages)
    ]);
    const links = document.createElement('div');
    links.className = 'arch-public-links';
    addLink(links, details.walkthroughVideoUrl, 'Watch walkthrough');
    addLink(links, details.virtualTourUrl, 'Open virtual tour');
    if (links.childNodes.length) body.appendChild(links);
    return card;
  }

  function renderGallery(item, exterior) {
    const details = item.details || {};
    const { card, body } = cardFor(item);
    detailsList(body, [
      ['Category', details.designCategory],
      ['Design style', details.designStyle],
      ['Materials', details.materials],
      ['Colour palette', details.colourPalette],
      ['Lighting', details.lightingDetails],
      [exterior ? 'Landscaping' : 'Furniture', exterior ? details.landscapingDetails : details.furnitureDetails]
    ]);
    imageGallery(body, [...values(details.gallery), ...values(details.beforeAfterImages)]);
    return card;
  }

  function renderDocument(item) {
    const details = item.details || {};
    const { card, body } = cardFor(item);
    detailsList(body, [['Category', details.documentCategory], ['Project', details.projectName]]);
    const links = document.createElement('div');
    links.className = 'arch-public-links';
    downloadLink(links, details.documentFileId, 'Download approved document');
    if (links.childNodes.length) body.appendChild(links);
    return card;
  }

  function renderProgress(item) {
    const details = item.details || {};
    const { card, body } = cardFor(item);
    text(body, 'div', details.currentStage, 'arch-public-meta');
    const progress = Math.max(0, Math.min(100, Number(details.progressPercentage) || 0));
    const track = document.createElement('div');
    track.className = 'arch-progress-track';
    const fill = document.createElement('span');
    fill.style.width = `${progress}%`;
    track.appendChild(fill);
    body.appendChild(track);
    detailsList(body, [
      ['Progress', `${progress}%`],
      ['Expected completion', details.expectedCompletionDate],
      ['Project status', details.projectStatus]
    ]);
    imageGallery(body, details.progressImages);
    return card;
  }

  function renderConsultation(item) {
    const details = item.details || {};
    const { card, body } = cardFor(item);
    detailsList(body, [['Category', details.consultationCategory]]);
    listBlock(body, 'What we cover', details.consultationFeatures);
    enquiryButton(body, item.title, details.enquiryButtonText);
    return card;
  }

  function renderTeamMember(item) {
    const details = item.details || {};
    const { card, body } = cardFor(item);
    detailsList(body, [
      ['Designation', details.designation],
      ['Specialization', details.specialization],
      ['Experience', details.experience],
      ['Qualification', details.qualification]
    ]);
    text(body, 'p', details.biography);
    const links = document.createElement('div');
    links.className = 'arch-public-links';
    addLink(links, details.portfolioLink, 'View portfolio');
    if (links.childNodes.length) body.appendChild(links);
    return card;
  }

  const renderers = {
    'project-showcase': renderProject,
    'architectural-service': renderService,
    'floor-plan': renderFloorPlan,
    visualization: renderVisualization,
    'interior-gallery': item => renderGallery(item, false),
    'exterior-gallery': item => renderGallery(item, true),
    document: renderDocument,
    'progress-update': renderProgress,
    consultation: renderConsultation,
    'team-member': renderTeamMember
  };

  function render(items) {
    Object.keys(sections).forEach(section => {
      const [sectionId, gridId] = sections[section];
      const grid = document.getElementById(gridId);
      const selected = items.filter(item => item.details.contentSection === section);
      if (sectionId) document.getElementById(sectionId).hidden = selected.length === 0;
      grid.replaceChildren();
      const renderItem = renderers[section];
      selected.forEach(item => grid.appendChild(renderItem(item)));
    });
  }

  async function load() {
    try {
      const response = await fetch('/api/architecture/content');
      if (!response.ok) throw new Error(`Architecture content request failed (${response.status}).`);
      const result = await response.json();
      if (!result.success || !Array.isArray(result.items)) {
        throw new Error('Architecture content response was invalid.');
      }
      const entries = result.items.filter(item => (
        item.page === 'architecture'
        && item.visible === true
        && item.details
        && item.details.publicationStatus === 'published'
        && item.details.active !== false
      ));
      entries.sort((a, b) => (
        (Number(a.details.displayOrder) || 0) - (Number(b.details.displayOrder) || 0)
      ));
      render(entries);
    } catch (error) {
      console.error('Could not load published Architecture content.', error);
    }
  }

  load();
})();
