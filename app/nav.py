"""Dashboard sidebar structure for all three roles — data, not hand-written HTML, so the
one shared renderer (app/templates/_sidebar_nav.html) can render all three consistently.
Items with "children" render as a collapsible group; items without render as a flat link.
"""


def student_nav_items():
    return [
        {"key": "my_courses", "label": "My Courses", "icon": "bi-collection-play", "endpoint": "dashboard.my_courses"},
        {"key": "ebooks", "label": "My eBooks", "icon": "bi-book", "endpoint": "dashboard.ebooks"},
        {"key": "messages", "label": "Messages", "icon": "bi-chat-dots", "endpoint": "messaging.inbox"},
        {"key": "purchases", "label": "Purchase History", "icon": "bi-receipt", "endpoint": "dashboard.purchases"},
        {"key": "badges", "label": "Badges", "icon": "bi-award", "endpoint": "dashboard.badges"},
        {"key": "blog_posts", "label": "My Blog Posts", "icon": "bi-file-earmark-text", "endpoint": "blog.mine"},
        {"key": "account", "label": "Account", "icon": "bi-person-gear", "endpoint": "dashboard.account"},
    ]


def instructor_nav_items():
    return [
        {"key": "overview", "label": "Analytics", "icon": "bi-graph-up", "endpoint": "instructor.overview"},
        {"key": "courses", "label": "My Courses", "icon": "bi-collection-play", "endpoint": "instructor.courses"},
        {"key": "ebooks", "label": "eBooks", "icon": "bi-book", "endpoint": "instructor.ebooks"},
        {"key": "bookings", "label": "Tutor Booking", "icon": "bi-calendar-check", "endpoint": "instructor.bookings"},
        {"key": "payouts", "label": "Payout Report", "icon": "bi-cash-coin", "endpoint": "instructor.payouts"},
        {"key": "zoom", "label": "Zoom Class Settings", "icon": "bi-camera-video", "endpoint": "instructor.zoom_settings"},
        {"key": "affiliate", "label": "Become an Affiliate", "icon": "bi-people", "endpoint": "instructor.affiliate"},
        {"key": "blog_posts", "label": "My Blog Posts", "icon": "bi-file-earmark-text", "endpoint": "blog.mine"},
        {"key": "profile", "label": "My Profile", "icon": "bi-person-gear", "endpoint": "instructor.profile"},
    ]


def admin_nav_items():
    return [
        {"key": "overview", "label": "Dashboard", "icon": "bi-speedometer2", "endpoint": "admin.overview"},
        {"key": "courses_group", "label": "Courses", "icon": "bi-collection-play", "children": [
            {"key": "courses", "label": "Manage Courses", "icon": "bi-collection-play", "endpoint": "admin.courses"},
            {"key": "course_new", "label": "Add Course", "icon": "bi-plus-square", "endpoint": "admin.course_new"},
            {"key": "categories", "label": "Categories", "icon": "bi-tags", "endpoint": "admin.categories"},
            {"key": "coupons", "label": "Coupons", "icon": "bi-ticket-perforated", "endpoint": "admin.coupons"},
        ]},
        {"key": "bookings_group", "label": "Tutor Bookings", "icon": "bi-calendar-check", "children": [
            {"key": "bookings", "label": "All Bookings", "icon": "bi-calendar-check", "endpoint": "admin.bookings"},
            {"key": "booking_add", "label": "Add Booking", "icon": "bi-calendar-plus", "endpoint": "admin.booking_add"},
            {"key": "booking_schedule", "label": "Instructor Schedule", "icon": "bi-calendar-week", "endpoint": "admin.booking_schedule"},
        ]},
        {"key": "ebooks_group", "label": "eBooks", "icon": "bi-book", "children": [
            {"key": "ebooks", "label": "All eBooks", "icon": "bi-book", "endpoint": "admin.ebooks"},
            {"key": "ebook_purchases", "label": "Purchase History", "icon": "bi-receipt", "endpoint": "admin.ebook_purchases"},
        ]},
        {"key": "enrollments", "label": "Enrollments", "icon": "bi-person-check", "endpoint": "admin.enrollments"},
        {"key": "reports", "label": "Revenue & Purchases", "icon": "bi-graph-up-arrow", "endpoint": "admin.reports"},
        {"key": "users_group", "label": "Users", "icon": "bi-people", "children": [
            {"key": "users_admin", "label": "Admins", "icon": "bi-shield-lock", "endpoint": "admin.users", "params": {"tab": "admin"}},
            {"key": "users_instructor", "label": "Instructors", "icon": "bi-easel", "endpoint": "admin.users", "params": {"tab": "instructor"}},
            {"key": "users_student", "label": "Students", "icon": "bi-mortarboard", "endpoint": "admin.users", "params": {"tab": "student"}},
        ]},
        {"key": "blog_group", "label": "Blog", "icon": "bi-file-earmark-text", "children": [
            {"key": "blog_manage", "label": "All Posts", "icon": "bi-file-earmark-text", "endpoint": "blog.admin_manage"},
            {"key": "blog_posts", "label": "My Blog Posts", "icon": "bi-pencil-square", "endpoint": "blog.mine"},
        ]},
        {"key": "messages", "label": "Messages", "icon": "bi-chat-dots", "endpoint": "messaging.inbox"},
        {"key": "settings_homepage", "label": "Homepage Builder", "icon": "bi-layout-text-window", "endpoint": "admin.settings_homepage"},
        {"key": "settings_group", "label": "Settings", "icon": "bi-gear", "children": [
            {"key": "settings_system", "label": "System", "icon": "bi-gear", "endpoint": "admin.settings_system"},
            {"key": "settings_website", "label": "Website", "icon": "bi-globe", "endpoint": "admin.settings_website"},
            {"key": "settings_payment", "label": "Payment Gateways", "icon": "bi-credit-card", "endpoint": "admin.settings_payment"},
        ]},
        {"key": "profile", "label": "Profile", "icon": "bi-person-gear", "endpoint": "admin.profile"},
    ]
