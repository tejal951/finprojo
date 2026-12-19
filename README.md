# FinProp - Luxury Real Estate & Finance Platform

A production-ready web platform showcasing luxury financial services, real estate, architecture, and interior design with scroll-driven animations.

## 📁 Files Overview

### Main Pages
- **index.html** - Home page with scroll-driven canvas animation and service cards
- **finance.html** - Finance services page with hero section
- **realestate.html** - Real Estate services page with hero section
- **architecture.html** - Architecture services page with hero section
- **interior.html** - Interior Design services page with hero section

### Image Assets Required
- **HS-001.png to HS-026.png** - Sequential frames for scroll animation (26 images total)
- **finance.jpg** - Finance hero background image
- **architecture.png** - Architecture hero background image
- **interior desgin.png** - Interior Design hero background image
- **real estate.png** - Real Estate hero background image

## 🎨 Features

### Home Page (index.html)
✅ **Canvas Animation**
- Sticky canvas that stays fixed while scrolling
- Maps scroll position to image frames (HS-001 to HS-026)
- 800vh scroll container for extended animation
- Retina display support (device pixel ratio)
- requestAnimationFrame rendering

✅ **Image Optimization**
- Immediate load of first frame
- Lazy-loading for remaining images
- requestIdleCallback batch preloading (10 images per batch)
- Smart caching system

✅ **Glass Panels**
- Three glassmorphism text panels
- Panel 1: Appears at ~10% scroll
- Panel 2: Appears at ~45% scroll
- Panel 3: Appears at ~75% scroll
- Smooth fade animations

✅ **Service Cards**
- Four interactive cards (Finance, Architecture, Interior, Real Estate)
- Hover effects with image zoom
- Responsive grid layout
- Direct links to respective service pages

### Service Pages (finance.html, realestate.html, architecture.html, interior.html)
✅ **Hero Sections**
- Full-screen background images
- Smooth gradient overlays
- Animated text content

✅ **Service Information**
- Feature cards with hover effects
- Statistics sections
- Professional descriptions

✅ **Consultation Forms**
- Dedicated contact forms for each service
- Form validation
- Mobile-responsive design
- Professional styling with glassmorphism

## 🚀 Getting Started

Install the Python dependencies, apply the additive Django migrations, then start the integrated site:

```powershell
python -m pip install -r requirements.txt
python manage.py migrate
python server.py
```

Open `http://127.0.0.1:5500/`. The public HTML pages and APIs are served by Django; `python server.py` also keeps the existing scheduled email reminders running.

For a new local setup, copy `.env.example` to `.env` only if `.env` does not already exist. Keep credentials in `.env`; it is gitignored. The example is for local development only. Set production secrets through Render's environment settings instead.

### Django backend and staff portal

Django uses the existing `data/finprop.db`; current customer accounts, enquiries, listings, and settings remain in place. Django adds its staff accounts and session tables to that same database. Existing public URLs and form API shapes are retained.

Create the first Super Admin interactively:

```powershell
python manage.py createsuperuser
```

Create departmental or Support accounts as needed. The command prompts for the password without putting it in shell history:

```powershell
python manage.py create_staff staff@example.com --role finance --name "Finance Team"
```

Supported staff roles: `finance`, `real_estate`, `architecture`, `interior`, and `support`. Super Admins manage all departments; department staff can access their own enquiries and published content; Support can manage enquiries across departments but cannot publish content. Access is enforced by Django on the server, not just hidden in the portal UI.

The custom admin portal sign-in is available at `/admin-portal/`. The dashboard at `/admin/dashboard.html` requires an active staff session; the login URL is only an entry point, not a substitute for authentication. Passwords are stored using Django's password hashers, and authenticated admin actions use Django sessions and CSRF protection.

Real Estate staff and Super Admins set one **Available Flats** count per property in the **Add/Edit Live Availability** form. The count appears on the public property card and in its details. Older tower-level inventory remains available to administrators for history and compatibility, but does not control the customer-facing count or display.

For deployment, set `DJANGO_DEBUG=0`, a unique `DJANGO_SECRET_KEY`, and `DJANGO_ALLOWED_HOSTS` in the environment. Keep `.env` out of source control; only the local development fallback key is suitable for local testing.

### Cloudflare Worker + Render deployment

The Cloudflare Worker URL currently serves the static site; Django API requests must be proxied to a Python backend. The included `render.yaml` deploys Django and persistent PostgreSQL on Render. OTPs use PostgreSQL for cross-request persistence and Resend's HTTPS API for delivery.

1. Connect this repository to Render using the Blueprint at `render.yaml`. The service build runs migrations and bootstraps the initial admin once.
2. Before the first deploy, set `INITIAL_ADMIN_PASSWORD` in Render's environment settings. The initial admin email is `admin.finprop@gmail.com`; Django validates the password during bootstrap.
3. Verify a sender domain in Resend, create an API key, and set `RESEND_API_KEY` and `EMAIL_FROM` in Render. The sender must be on the verified domain.
4. Deploy the Cloudflare Worker from `wrangler.toml` with `npx wrangler deploy`. It proxies requests to `https://finprop-backend.onrender.com`; update `DJANGO_ORIGIN` if Render gives the service a different URL.
5. If you use a custom domain, add it to Render's `DJANGO_ALLOWED_HOSTS` and `DJANGO_CSRF_TRUSTED_ORIGINS` values.

The Render service and PostgreSQL database require a paid plan. Keep all passwords and API keys in provider environment settings, not source control. The local SMTP-backed OTP flow remains available during development.

## 📱 Responsive Design

- Mobile responsive (supports 480px and above)
- Adaptive typography using CSS clamp()
- Touch-friendly interactions
- Optimized for all screen sizes

## 🎯 Navigation

**From Home Page:**
- Scroll through the canvas animation
- Click any service card to navigate to that service's page
- Use navigation links in header

**From Service Pages:**
- Use header navigation to switch between pages
- "Get Consultation" button scrolls to contact form
- "Back to Home" via logo or Home link

## 💻 Browser Compatibility

- Modern browsers (Chrome, Firefox, Safari, Edge)
- CSS Grid and Flexbox support required
- Canvas API support required
- requestIdleCallback support (with fallback)

## 📊 Performance

- Lazy image loading reduces initial load time
- Batch preloading prevents blocking
- requestIdleCallback uses browser idle time
- Efficient RAF-based animations
- Optimized CSS transitions

## 🎨 Customization

### Colors
- Gold accent: `#d4af37`
- Light gold: `#f0d965`
- Black background: `#000`
- Edit in CSS `:root` or inline styles

### Content
- Edit section titles and descriptions directly in HTML
- Update form fields as needed
- Customize glass panel content

### Images
- Replace hero images with your own
- Ensure proper naming (HS-001.png to HS-026.png)
- Use high-quality images for best results

## 📋 Form Data

Forms are ready for backend integration:
- Finance form: Investment amount, financial goals
- Real Estate form: Property type, budget range
- Architecture form: Project type, scope
- Interior Design form: Style preferences, budget

Submissions are stored by the Django-served API in the existing SQLite database.

## ✨ Accessibility Features

- Semantic HTML structure
- ARIA-compliant navigation
- Keyboard navigation support
- High contrast ratios
- Readable font sizes

## 📄 License

Created for FinProp - Luxury Real Estate & Finance Management Platform

---

**Questions or Issues?** Review the CSS and JavaScript comments for detailed implementation notes.
