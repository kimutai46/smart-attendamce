# app.py - COMPLETE Smart Attendance System with All Features
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
from flask_login import LoginManager, login_user, logout_user, login_required, current_user
from database import db, Institution, Department, User, Student, Class, Course, Attendance, StaffAttendance
from datetime import datetime, date, timedelta
from functools import wraps
import pandas as pd

app = Flask(__name__)
app.config['SECRET_KEY'] = 'smart-attendance-secret-key-2024'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///attendance.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False

db.init_app(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'

@login_manager.user_loader
def load_user(user_id):
    return User.query.get(int(user_id))

def role_required(roles):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            if not current_user.is_authenticated:
                return redirect(url_for('login'))
            if current_user.role not in roles:
                flash('Access denied.', 'danger')
                return redirect(url_for('dashboard'))
            return f(*args, **kwargs)
        return decorated_function
    return decorator

@app.context_processor
def inject_institution():
    """Make institution available to all templates"""
    if current_user.is_authenticated and 'institution_id' in session:
        inst = Institution.query.get(session['institution_id'])
        return {'institution': inst}
    return {'institution': None}

# ==================== AUTH ROUTES ====================

@app.route('/')
def index():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return render_template('landing.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        institution_code = request.form.get('institution_code', '').strip().upper()
        username = request.form.get('username', '').strip()
        password = request.form.get('password', '')
        
        print(f"Login attempt: Code={institution_code}, User={username}")
        
        institution = Institution.query.filter_by(code=institution_code).first()
        if not institution:
            institution = Institution.query.filter(Institution.code.ilike(institution_code)).first()
        
        if not institution:
            flash(f'Institution code "{institution_code}" not found.', 'danger')
            return render_template('login.html')
        
        print(f"Found institution: {institution.name} (ID: {institution.id})")
        
        user = User.query.filter_by(institution_id=institution.id, username=username).first()
        
        if not user:
            flash(f'User "{username}" not found in {institution.name}.', 'danger')
            return render_template('login.html')
        
        print(f"Found user: {user.full_name} (Role: {user.role})")
        
        if user.check_password(password):
            if not user.is_active:
                flash('Account deactivated. Contact administrator.', 'danger')
                return render_template('login.html')
            
            login_user(user)
            session['institution_id'] = institution.id
            session['institution_name'] = institution.name
            flash(f'Welcome, {user.full_name}!', 'success')
            
            if user.role == 'admin':
                return redirect(url_for('admin_dashboard'))
            elif user.role == 'hod':
                return redirect(url_for('hod_dashboard'))
            else:
                return redirect(url_for('lecturer_dashboard'))
        else:
            flash('Invalid password.', 'danger')
    
    return render_template('login.html')

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        institution_name = request.form.get('institution_name', '').strip()
        institution_code = request.form.get('institution_code', '').strip().upper()
        institution_email = request.form.get('institution_email', '').strip()
        admin_username = request.form.get('admin_username', '').strip()
        admin_password = request.form.get('admin_password', '')
        admin_name = request.form.get('admin_name', '').strip()
        admin_email = request.form.get('admin_email', '').strip()
        
        errors = []
        if len(institution_name) < 3: errors.append('Institution name must be at least 3 characters')
        if len(institution_code) < 3: errors.append('Institution code must be at least 3 characters')
        if len(admin_password) < 6: errors.append('Password must be at least 6 characters')
        
        if Institution.query.filter_by(code=institution_code).first():
            errors.append('Institution code already exists')
        
        if errors:
            for error in errors: flash(f'{error}', 'danger')
            return render_template('register.html')
        
        institution = Institution(
            name=institution_name, code=institution_code, email=institution_email,
            phone=request.form.get('institution_phone', ''),
            address=request.form.get('institution_address', '')
        )
        db.session.add(institution)
        db.session.flush()
        
        admin = User(
            institution_id=institution.id, username=admin_username,
            full_name=admin_name, email=admin_email, role='admin', staff_id='ADM001'
        )
        admin.set_password(admin_password)
        db.session.add(admin)
        
        for dept_name, dept_code in [('Computer Science','CS'),('Mathematics','MATH'),('Physics','PHY'),('English','ENG')]:
            db.session.add(Department(institution_id=institution.id, name=dept_name, code=dept_code))
        
        db.session.commit()
        
        flash('Institution registered successfully!', 'success')
        flash(f'Institution Code: {institution_code}', 'info')
        flash(f'Admin Username: {admin_username}', 'info')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    session.clear()
    return redirect(url_for('index'))

@app.route('/dashboard')
@login_required
def dashboard():
    if current_user.role == 'admin':
        return redirect(url_for('admin_dashboard'))
    elif current_user.role == 'hod':
        return redirect(url_for('hod_dashboard'))
    else:
        return redirect(url_for('lecturer_dashboard'))

# ==================== ADMIN ROUTES ====================

@app.route('/admin/dashboard')
@login_required
@role_required(['admin'])
def admin_dashboard():
    inst_id = session.get('institution_id')
    stats = {
        'departments': Department.query.filter_by(institution_id=inst_id).count(),
        'teaching': User.query.filter_by(institution_id=inst_id, staff_type='teaching').filter(User.role.in_(['lecturer','hod'])).count(),
        'non_teaching': User.query.filter_by(institution_id=inst_id, staff_type='non-teaching').count(),
        'students': Student.query.filter_by(institution_id=inst_id, is_active=True).count(),
        'classes': Class.query.filter_by(institution_id=inst_id).count()
    }
    return render_template('admin/dashboard.html', stats=stats)

@app.route('/admin/departments', methods=['GET', 'POST'])
@login_required
@role_required(['admin'])
def admin_departments():
    inst_id = session.get('institution_id')
    if request.method == 'POST':
        dept = Department(
            institution_id=inst_id, name=request.form.get('name'),
            code=request.form.get('code').upper(),
            hod_name=request.form.get('hod_name', ''),
            hod_email=request.form.get('hod_email', '')
        )
        db.session.add(dept); db.session.commit()
        flash('Department added!', 'success')
        return redirect(url_for('admin_departments'))
    departments = Department.query.filter_by(institution_id=inst_id).all()
    return render_template('admin/departments.html', departments=departments)

@app.route('/admin/staff/teaching', methods=['GET', 'POST'])
@login_required
@role_required(['admin'])
def admin_teaching_staff():
    inst_id = session.get('institution_id')
    if request.method == 'POST':
        user = User(
            institution_id=inst_id, username=request.form.get('username'),
            full_name=request.form.get('full_name'), email=request.form.get('email'),
            role=request.form.get('role'), department_id=request.form.get('department_id'),
            staff_id=request.form.get('staff_id'), staff_type='teaching',
            phone=request.form.get('phone', '')
        )
        user.set_password(request.form.get('password'))
        db.session.add(user); db.session.commit()
        flash('Teaching staff added!', 'success')
        return redirect(url_for('admin_teaching_staff'))
    departments = Department.query.filter_by(institution_id=inst_id).all()
    staff = User.query.filter_by(institution_id=inst_id, staff_type='teaching').filter(User.role!='admin').all()
    return render_template('admin/teaching_staff.html', departments=departments, staff=staff)

@app.route('/admin/staff/non-teaching', methods=['GET', 'POST'])
@login_required
@role_required(['admin'])
def admin_non_teaching_staff():
    inst_id = session.get('institution_id')
    if request.method == 'POST':
        user = User(
            institution_id=inst_id, username=request.form.get('username'),
            full_name=request.form.get('full_name'), email=request.form.get('email'),
            role=request.form.get('role'), department_id=request.form.get('department_id'),
            staff_id=request.form.get('staff_id'), staff_type='non-teaching',
            phone=request.form.get('phone', '')
        )
        user.set_password(request.form.get('password'))
        db.session.add(user); db.session.commit()
        flash('Non-teaching staff added!', 'success')
        return redirect(url_for('admin_non_teaching_staff'))
    departments = Department.query.filter_by(institution_id=inst_id).all()
    staff = User.query.filter_by(institution_id=inst_id, staff_type='non-teaching').all()
    return render_template('admin/non_teaching_staff.html', departments=departments, staff=staff)

@app.route('/admin/classes', methods=['GET', 'POST'])
@login_required
@role_required(['admin'])
def admin_classes():
    inst_id = session.get('institution_id')
    if request.method == 'POST':
        cls = Class(
            institution_id=inst_id, class_name=request.form.get('class_name'),
            year=request.form.get('year', date.today().year),
            department_id=request.form.get('department_id')
        )
        db.session.add(cls); db.session.commit()
        flash('Class added!', 'success')
        return redirect(url_for('admin_classes'))
    departments = Department.query.filter_by(institution_id=inst_id).all()
    classes = Class.query.filter_by(institution_id=inst_id).all()
    return render_template('admin/classes.html', departments=departments, classes=classes)

@app.route('/admin/students')
@login_required
@role_required(['admin'])
def admin_students():
    inst_id = session.get('institution_id')
    students = Student.query.filter_by(institution_id=inst_id, is_active=True).all()
    return render_template('admin/students.html', students=students)

@app.route('/admin/reports')
@login_required
@role_required(['admin'])
def admin_reports():
    inst_id = session.get('institution_id')
    date_from = request.args.get('date_from', (date.today().replace(day=1)).isoformat())
    date_to = request.args.get('date_to', date.today().isoformat())
    
    attendance_data = []
    records = Attendance.query.filter(
        Attendance.institution_id == inst_id,
        Attendance.date >= date_from, Attendance.date <= date_to
    ).all()
    
    for r in records:
        student = Student.query.get(r.student_id)
        course = Course.query.get(r.course_id)
        cls = Class.query.get(student.class_id) if student else None
        attendance_data.append({
            'reg_no': student.reg_no if student else '',
            'name': student.full_name if student else '',
            'class': cls.class_name if cls else '',
            'course': course.course_name if course else '',
            'date': r.date, 'status': r.status
        })
    
    return render_template('admin/reports.html', attendance_data=attendance_data)

@app.route('/admin/settings', methods=['GET', 'POST'])
@login_required
@role_required(['admin'])
def admin_settings():
    inst_id = session.get('institution_id')
    institution = Institution.query.get(inst_id)
    
    if request.method == 'POST':
        institution.address = request.form.get('address', '')
        institution.phone = request.form.get('phone', '')
        institution.email = request.form.get('email', '')
        institution.map_location = request.form.get('map_location', '')
        db.session.commit()
        flash('Settings updated!', 'success')
        return redirect(url_for('admin_settings'))
    
    return render_template('admin/settings.html', institution=institution)

@app.route('/admin/staff/toggle/<int:user_id>')
@login_required
@role_required(['admin'])
def toggle_staff(user_id):
    user = User.query.get_or_404(user_id)
    user.is_active = not user.is_active
    db.session.commit()
    flash(f'Status updated for {user.full_name}', 'success')
    return redirect(request.referrer)

@app.route('/admin/staff/delete/<int:user_id>')
@login_required
@role_required(['admin'])
def delete_staff(user_id):
    user = User.query.get_or_404(user_id)
    db.session.delete(user); db.session.commit()
    flash(f'{user.full_name} deleted!', 'success')
    return redirect(request.referrer)

# ==================== HOD ROUTES ====================

@app.route('/hod/dashboard')
@login_required
@role_required(['hod'])
def hod_dashboard():
    inst_id = session.get('institution_id')
    dept_id = current_user.department_id
    stats = {
        'teaching': User.query.filter_by(institution_id=inst_id, department_id=dept_id, staff_type='teaching').count(),
        'non_teaching': User.query.filter_by(institution_id=inst_id, department_id=dept_id, staff_type='non-teaching').count(),
        'students': Student.query.filter_by(institution_id=inst_id, department_id=dept_id).count()
    }
    return render_template('hod/dashboard.html', stats=stats)

@app.route('/hod/mark-attendance', methods=['GET', 'POST'])
@login_required
@role_required(['hod'])
def hod_mark_attendance():
    inst_id = session.get('institution_id')
    dept_id = current_user.department_id
    staff_type = request.args.get('type', 'teaching')
    staff = User.query.filter_by(institution_id=inst_id, department_id=dept_id, staff_type=staff_type, is_active=True).all()
    
    if request.method == 'POST':
        for s in staff:
            status = request.form.get(f'status_{s.id}')
            if status:
                db.session.add(StaffAttendance(
                    institution_id=inst_id, staff_id=s.id, department_id=dept_id,
                    date=request.form.get('date', date.today().isoformat()),
                    time_slot=request.form.get('time_slot', 'Morning'),
                    status=status, staff_type=staff_type, marked_by=current_user.id
                ))
        db.session.commit()
        flash('Attendance saved!', 'success')
        return redirect(url_for('hod_mark_attendance', type=staff_type))
    
    return render_template('hod/mark_attendance.html', staff=staff, staff_type=staff_type)

@app.route('/hod/view-attendance')
@login_required
@role_required(['hod'])
def hod_view_attendance():
    inst_id = session.get('institution_id')
    dept_id = current_user.department_id
    staff_type = request.args.get('type', 'teaching')
    date_from = request.args.get('date_from', (date.today()-timedelta(days=30)).isoformat())
    date_to = request.args.get('date_to', date.today().isoformat())
    
    records = StaffAttendance.query.filter(
        StaffAttendance.institution_id == inst_id, StaffAttendance.department_id == dept_id,
        StaffAttendance.staff_type == staff_type,
        StaffAttendance.date >= date_from, StaffAttendance.date <= date_to
    ).all()
    
    return render_template('hod/view_attendance.html', records=records, staff_type=staff_type)

# ==================== LECTURER ROUTES ====================

@app.route('/lecturer/dashboard')
@login_required
@role_required(['lecturer'])
def lecturer_dashboard():
    inst_id = session.get('institution_id')
    dept_id = current_user.department_id
    stats = {
        'students': Student.query.filter_by(institution_id=inst_id, department_id=dept_id, is_active=True).count(),
        'courses': Course.query.filter_by(institution_id=inst_id, department_id=dept_id).count()
    }
    return render_template('lecturer/dashboard.html', stats=stats)

@app.route('/lecturer/take-attendance', methods=['GET', 'POST'])
@login_required
@role_required(['lecturer'])
def lecturer_take_attendance():
    inst_id = session.get('institution_id')
    dept_id = current_user.department_id
    courses = Course.query.filter_by(institution_id=inst_id, department_id=dept_id).all()
    course_id = request.args.get('course_id')
    students = []
    if course_id:
        course = Course.query.get(course_id)
        if course:
            students = Student.query.filter_by(class_id=course.class_id, is_active=True).all()
    
    if request.method == 'POST':
        for s in students:
            status = request.form.get(f'status_{s.id}')
            if status:
                db.session.add(Attendance(
                    institution_id=inst_id, student_id=s.id, course_id=course_id,
                    date=request.form.get('date', date.today().isoformat()),
                    time_slot=request.form.get('time_slot', 'Morning'),
                    status=status, lecturer_id=current_user.id
                ))
        db.session.commit()
        flash('Attendance saved successfully!', 'success')
        return redirect(url_for('lecturer_take_attendance', course_id=course_id))
    
    return render_template('lecturer/take_attendance.html', courses=courses, students=students, course_id=course_id)

@app.route('/lecturer/students', methods=['GET', 'POST'])
@login_required
@role_required(['lecturer'])
def lecturer_students():
    inst_id = session.get('institution_id')
    dept_id = current_user.department_id
    classes = Class.query.filter_by(institution_id=inst_id, department_id=dept_id).all()
    students = Student.query.filter_by(institution_id=inst_id, department_id=dept_id, is_active=True).all()
    return render_template('lecturer/students.html', students=students, classes=classes)

@app.route('/lecturer/add-student', methods=['POST'])
@login_required
@role_required(['lecturer'])
def lecturer_add_student():
    inst_id = session.get('institution_id')
    dept_id = current_user.department_id
    
    reg_no = request.form.get('reg_no', '').strip()
    full_name = request.form.get('full_name', '').strip()
    class_id = request.form.get('class_id')
    parent_name = request.form.get('parent_name', '').strip()
    parent_email = request.form.get('parent_email', '').strip()
    parent_phone = request.form.get('parent_phone', '').strip()
    
    if not reg_no or not full_name or not class_id:
        flash('Registration number, full name, and class are required.', 'danger')
        return redirect(url_for('lecturer_students'))
    
    existing = Student.query.filter_by(institution_id=inst_id, reg_no=reg_no).first()
    if existing:
        flash(f'Student {reg_no} already exists!', 'danger')
        return redirect(url_for('lecturer_students'))
    
    student = Student(
        institution_id=inst_id, reg_no=reg_no, full_name=full_name,
        class_id=class_id, department_id=dept_id,
        parent_name=parent_name, parent_email=parent_email, parent_phone=parent_phone
    )
    db.session.add(student); db.session.commit()
    flash(f'Student {full_name} added successfully!', 'success')
    return redirect(url_for('lecturer_students'))

@app.route('/lecturer/import-students', methods=['POST'])
@login_required
@role_required(['lecturer'])
def lecturer_import_students():
    inst_id = session.get('institution_id')
    dept_id = current_user.department_id
    
    if 'csv_file' not in request.files:
        flash('No file uploaded.', 'danger')
        return redirect(url_for('lecturer_students'))
    
    file = request.files['csv_file']
    if file.filename == '':
        flash('No file selected.', 'danger')
        return redirect(url_for('lecturer_students'))
    
    if not file.filename.endswith('.csv'):
        flash('Please upload a CSV file.', 'danger')
        return redirect(url_for('lecturer_students'))
    
    try:
        df = pd.read_csv(file)
        required_cols = ['reg_no', 'full_name', 'class_id']
        
        missing = [col for col in required_cols if col not in df.columns]
        if missing:
            flash(f'Missing columns: {", ".join(missing)}. Required: reg_no, full_name, class_id', 'danger')
            return redirect(url_for('lecturer_students'))
        
        imported = 0
        skipped = 0
        
        for idx, row in df.iterrows():
            reg_no = str(row['reg_no']).strip()
            full_name = str(row['full_name']).strip()
            class_id = row['class_id']
            
            if not reg_no or not full_name:
                skipped += 1
                continue
            
            existing = Student.query.filter_by(institution_id=inst_id, reg_no=reg_no).first()
            if existing:
                skipped += 1
                continue
            
            student = Student(
                institution_id=inst_id,
                reg_no=reg_no,
                full_name=full_name,
                class_id=int(class_id),
                department_id=dept_id,
                parent_name=str(row.get('parent_name', '')).strip() if 'parent_name' in df.columns else '',
                parent_email=str(row.get('parent_email', '')).strip() if 'parent_email' in df.columns else '',
                parent_phone=str(row.get('parent_phone', '')).strip() if 'parent_phone' in df.columns else ''
            )
            db.session.add(student)
            imported += 1
        
        db.session.commit()
        flash(f'✅ Imported: {imported} students | ⏭️ Skipped: {skipped}', 'success')
        
    except Exception as e:
        flash(f'Error: {str(e)}', 'danger')
    
    return redirect(url_for('lecturer_students'))

# ==================== MAIN ====================

if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True, port=5000)