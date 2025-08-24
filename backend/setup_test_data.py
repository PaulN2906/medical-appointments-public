"""
Test Data Setup Script
Workflow rulare teste:
1. Setup (creeaza automat test_config.py): python setup_test_data.py
2. Ruleaza testele: enhanced_sqlite_load_test.py; test_race_async.py
3. Pentru cleanup: python setup_test_data.py --cleanup-only
"""
import os
import sys
import django
from datetime import datetime, timedelta
from django.utils import timezone
from django.core.exceptions import ValidationError
from django.db import transaction, IntegrityError

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'backend.settings')
django.setup()

from django.contrib.auth.models import User
from authentication.models import UserProfile
from doctors.models import Doctor, Schedule
from patients.models import Patient
from appointments.models import Appointment

class TestDataSetup:
    """
    Clasa pentru setup controlat al datelor de test
    """
    
    def __init__(self, num_patients=20):
        self.num_patients = num_patients
        self.test_prefix = "loadtest"  # Prefix consistent pentru toate entitatile
        self.doctor_username = f"{self.test_prefix}_doctor"
        self.patient_prefix = f"{self.test_prefix}_patient"
        
    def cleanup_existing_data(self):
        """Curatare completa a datelor de test existente"""
        print("Se curata datele de test existente...")
        
        try:
            # Sterge toate appointment-urile de test
            test_appointments = Appointment.objects.filter(
                doctor__user__username__startswith=self.test_prefix
            )
            deleted_appointments = test_appointments.count()
            test_appointments.delete()
            
            # Sterge schedule-urile de test
            test_schedules = Schedule.objects.filter(
                doctor__user__username__startswith=self.test_prefix
            )
            deleted_schedules = test_schedules.count()
            test_schedules.delete()
            
            # Sterge utilizatorii de test (cascade va sterge si profilurile)
            test_users = User.objects.filter(username__startswith=self.test_prefix)
            deleted_users = test_users.count()
            test_users.delete()
            
            print(f"Sterse: {deleted_users} utilizatori, {deleted_schedules} oraruri, {deleted_appointments} programari")
            
        except Exception as e:
            print(f"Avertisment la curatare: {e}")
            # Continue anyway - poate fi prima rulare
    
    def validate_environment(self):
        """Valideaza ca mediul Django este configurat corect"""
        print("Se valideaza mediul...")
        
        try:
            # Test database connection
            User.objects.count()
            print("Conexiune la baza de date: OK")
            
            # Test timezone
            current_tz = timezone.get_current_timezone()
            print(f"Fus orar: {current_tz}")
            
            # Test required apps
            required_apps = ['authentication', 'doctors', 'patients', 'appointments']
            from django.apps import apps
            for app_name in required_apps:
                apps.get_app_config(app_name)
            print(f"Aplicatii necesare incarcate: {', '.join(required_apps)}")
            
        except Exception as e:
            print(f"Validarea mediului a esuat: {e}")
            sys.exit(1)
    
    @transaction.atomic
    def create_test_doctor(self):
        """Creeaza doctor de test cu date consistente"""
        print("Se creeaza doctorul de test...")
        
        try:
            doctor_user = User.objects.create_user(
                username=self.doctor_username,
                email=f"{self.doctor_username}@test.com",
                first_name="Dr. Test",
                last_name="LoadTest",
                password="TestPassword123!"
            )
            
            # Creeaza profile
            UserProfile.objects.create(
                user=doctor_user,
                role='doctor',
                phone_number="+40712345678"
            )
            
            # Creeaza doctor
            doctor = Doctor.objects.create(
                user=doctor_user,
                speciality="Load Testing Medicine",
                description="Doctor dedicat pentru testarea incarcarii sistemului"
            )
            
            print(f"Doctor creat: {doctor.user.username} (ID: {doctor.id})")
            return doctor
            
        except IntegrityError as e:
            print(f"Crearea doctorului a esuat: {e}")
            raise
    
    @transaction.atomic  
    def create_test_schedule(self, doctor):
        """Creeaza schedule pentru testare"""
        print("Se creeaza orarul de test...")
        
        # Calculeaza urmatoarea zi lucratoare
        tomorrow = timezone.now().date() + timedelta(days=1)
        while tomorrow.weekday() >= 5:  # Skip weekend
            tomorrow += timedelta(days=1)
        
        try:
            schedule = Schedule.objects.create(
                doctor=doctor,
                date=tomorrow,
                start_time="12:00:00",
                end_time="12:30:00",
                is_available=True
            )
            
            print(f"Orar creat: {schedule.date} {schedule.start_time} (ID: {schedule.id})")
            return schedule
            
        except ValidationError as e:
            print(f"Crearea orarului a esuat: {e}")
            raise
    
    @transaction.atomic
    def create_test_patients(self):
        """Creeaza pacienti de test in batch pentru eficienta"""
        print(f"Se creeaza {self.num_patients} pacienti de test...")
        
        patients = []
        
        try:
            for i in range(self.num_patients):
                username = f"{self.patient_prefix}_{i:02d}"  # 00, 01, 02...
                
                user = User.objects.create_user(
                    username=username,
                    email=f"{username}@test.com",
                    first_name=f"Patient{i:02d}",
                    last_name="LoadTest",
                    password="TestPassword123!"
                )
                
                # Profile
                UserProfile.objects.create(
                    user=user,
                    role='patient',
                    phone_number=f"+4071234{i:04d}"
                )
                
                # Patient
                patient = Patient.objects.create(
                    user=user,
                    date_of_birth=timezone.now().date() - timedelta(days=365*30)  # 30 years old
                )
                
                patients.append(patient)
            
            print(f"Creati {len(patients)} pacienti cu succes")
            return patients
            
        except Exception as e:
            print(f"Crearea pacientilor a esuat: {e}")
            raise
    
    def verify_setup(self, doctor, schedule, patients):
        """Verifica ca setup-ul a fost realizat corect"""
        print("Se verifica setup-ul datelor de test...")
        
        # Verifica doctor
        assert doctor.user.username == self.doctor_username
        assert hasattr(doctor.user, 'profile')
        assert doctor.user.profile.role == 'doctor'
        
        # Verifica schedule
        assert schedule.doctor == doctor
        assert schedule.is_available == True
        assert schedule.date > timezone.now().date()
        
        # Verifica pacienti
        assert len(patients) == self.num_patients
        for i, patient in enumerate(patients):
            expected_username = f"{self.patient_prefix}_{i:02d}"
            assert patient.user.username == expected_username
            assert patient.user.profile.role == 'patient'
        
        # Verifica ca nu exista appointment-uri
        existing_appointments = Appointment.objects.filter(schedule=schedule)
        assert existing_appointments.count() == 0
        
        print("Toate verificarile au trecut")
    
    def generate_test_config(self, doctor, schedule):
        """Genereaza configuratia pentru scripturile de test"""
        config = {
            'DOCTOR_ID': doctor.id,
            'SCHEDULE_ID': schedule.id,
            'DOCTOR_USERNAME': doctor.user.username,
            'SCHEDULE_DATE': schedule.date.isoformat(),
            'SCHEDULE_TIME': f"{schedule.start_time} - {schedule.end_time}",
            'NUM_PATIENTS': self.num_patients,
            'PATIENT_PREFIX': self.patient_prefix
        }
        
        # Salveaza in fisier pentru referinta
        config_file = 'test_config.py'
        with open(config_file, 'w') as f:
            f.write("# Auto-generated test configuration\n")
            f.write("# Generated at: " + datetime.now().isoformat() + "\n\n")
            for key, value in config.items():
                if isinstance(value, str):
                    f.write(f"{key} = '{value}'\n")
                else:
                    f.write(f"{key} = {value}\n")
        
        print(f"Configuratia a fost salvata in: {config_file}")
        return config
    
    def run_setup(self):
        """Ruleaza setup-ul complet"""
        print("Pornire setup date de test")
        print("=" * 60)
        
        try:
            # 1. Validare mediu
            self.validate_environment()
            
            # 2. Curatare date existente  
            self.cleanup_existing_data()
            
            # 3. Creare entitati noi
            doctor = self.create_test_doctor()
            schedule = self.create_test_schedule(doctor)
            patients = self.create_test_patients()
            
            # 4. Verificare setup
            self.verify_setup(doctor, schedule, patients)
            
            # 5. Generare configuratie
            config = self.generate_test_config(doctor, schedule)
            
            # 6. Rezumat final
            print("\nSetup finalizat cu succes!")
            print("=" * 60)
            print("Mediul de test este gata:")
            print(f"ID Doctor: {doctor.id} ({doctor.user.username})")
            print(f"ID Orar: {schedule.id}")
            print(f"Data/Ora: {schedule.date} {schedule.start_time}")
            print(f"Pacienti: {len(patients)} pregatiti pentru testare concurenta")
            print(f"Configuratie: salvata in test_config.py")
            
            print("\nUtilizare:")
            print("    python enhanced_sqlite_load_test.py")
            print(f"    python test_race_async.py {doctor.id} {schedule.id}")
            
            return doctor.id, schedule.id
            
        except Exception as e:
            print(f"\nSetup ESUAT: {e}")
            import traceback
            traceback.print_exc()
            sys.exit(1)

def main():
    """Functia principala"""
    import argparse
    
    parser = argparse.ArgumentParser(description='Setup test data for load testing')
    parser.add_argument('--patients', type=int, default=20, 
                       help='Number of test patients to create (default: 20)')
    parser.add_argument('--cleanup-only', action='store_true',
                       help='Only cleanup existing test data')
    
    args = parser.parse_args()
    
    setup = TestDataSetup(num_patients=args.patients)
    
    if args.cleanup_only:
        print("Mod curatare - se sterg doar datele de test")
        setup.cleanup_existing_data()
        print("Curatare finalizata")
        return
    
    # Run full setup
    doctor_id, schedule_id = setup.run_setup()
    return doctor_id, schedule_id

if __name__ == "__main__":
    main()
