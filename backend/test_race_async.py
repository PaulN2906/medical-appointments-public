"""
Test asincron pentru race condition
"""
import asyncio
import aiohttp
import json
import sys

BASE_URL = "http://127.0.0.1:8000/api"

# Incarca configuratia auto-generata
try:
    from test_config import DOCTOR_ID, SCHEDULE_ID, PATIENT_PREFIX, NUM_PATIENTS
    CONCURRENT_REQUESTS = NUM_PATIENTS
    print(f"Se foloseste configuratia auto-generata: Doctor {DOCTOR_ID}, Orar {SCHEDULE_ID}")
except ImportError:
    # Fallback
    DOCTOR_ID = 4
    SCHEDULE_ID = 54
    PATIENT_PREFIX = "test_patient"
    CONCURRENT_REQUESTS = 20
    print("Se foloseste configuratia fallback - ruleaza setup_test_data.py mai intai!")

class AsyncTester:
    def __init__(self):
        self.patient_prefix = PATIENT_PREFIX
    
    async def login_user(self, session, username, password):
        """Login si obtinere token"""
        login_data = {
            'username': username,
            'password': password
        }
        
        try:
            async with session.post(f"{BASE_URL}/auth/users/login/", json=login_data) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    return data.get('token'), data.get('patient_id')
                else:
                    text = await resp.text()
                    print(f"Login esuat pentru {username}: {resp.status} - {text}")
                    return None, None
        except Exception as e:
            print(f"Eroare la login pentru {username}: {e}")
            return None, None
    
    async def make_appointment(self, session, token, patient_id, request_id):
        """Incercare programare"""
        headers = {'Authorization': f'Bearer {token}'}
        appointment_data = {
            'doctor': DOCTOR_ID,
            'patient': patient_id,
            'schedule': SCHEDULE_ID,
            'notes': f'Test programare race condition #{request_id}'
        }
        
        try:
            async with session.post(
                f"{BASE_URL}/appointments/",
                json=appointment_data,
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=10)
            ) as resp:
                response_text = await resp.text()
                
                return {
                    'success': resp.status == 201,
                    'status': resp.status,
                    'response': response_text,
                    'patient_id': patient_id,
                    'request_id': request_id
                }
        except Exception as e:
            return {
                'success': False,
                'status': 'eroare',
                'response': str(e),
                'patient_id': patient_id,
                'request_id': request_id
            }
    
    async def run_test(self):
        """Rulare test de concurenta"""
        print(f"Pornire test race condition cu {CONCURRENT_REQUESTS} cereri concurente...")
        print(f"   ID Doctor: {DOCTOR_ID}")
        print(f"   ID Orar: {SCHEDULE_ID}")
        
        async with aiohttp.ClientSession() as session:
            # 1. Login pentru toti pacientii
            print("Se autentifica pacientii...")
            login_tasks = []
            for i in range(CONCURRENT_REQUESTS):
                username = f"{self.patient_prefix}_{i:02d}"
                task = self.login_user(session, username, 'TestPassword123!')
                login_tasks.append(task)
            
            login_results = await asyncio.gather(*login_tasks)
            
            # Filtreaza rezultatele valide
            valid_logins = [(token, patient_id, i) for i, (token, patient_id) in enumerate(login_results) if token and patient_id]
            
            print(f"{len(valid_logins)} pacienti autentificati cu succes")
            
            if len(valid_logins) < CONCURRENT_REQUESTS:
                print(f"Doar {len(valid_logins)}/{CONCURRENT_REQUESTS} pacienti s-au autentificat cu succes")
            
            if len(valid_logins) == 0:
                print("Niciun pacient nu s-a putut autentifica. Verifica setup-ul!")
                return [], 0
            
            # 2. Fa appointment-uri simultane
            print(f"Se incearca {len(valid_logins)} programari concurente...")
            start_time = asyncio.get_event_loop().time()
            
            appointment_tasks = []
            for token, patient_id, request_id in valid_logins:
                task = self.make_appointment(session, token, patient_id, request_id)
                appointment_tasks.append(task)
            
            results = await asyncio.gather(*appointment_tasks)
            
            end_time = asyncio.get_event_loop().time()
            duration = end_time - start_time
            
            return results, duration
    
    def analyze_results(self, results, duration):
        """Analiza rezultate test"""
        print(f"\nRezultate test:")
        print(f"Durata: {duration:.2f} secunde")
        print(f"Numar total cereri: {len(results)}")
        
        successful = [r for r in results if r['success']]
        failed = [r for r in results if not r['success']]
        
        print(f"   Reusite: {len(successful)}")
        print(f"   Esuate: {len(failed)}")
        
        # Afiseaza primele cateva rezultate reusite
        if successful:
            print(f"\nProgramari reusite:")
            for result in successful[:3]:
                print(f"   Cerere #{result['request_id']}: Pacient {result['patient_id']}")
            if len(successful) > 3:
                print(f"   ... si inca {len(successful) - 3}")
        
        # Analizeaza motivele esecului
        if failed:
            print(f"\nProgramari esuate:")
            error_reasons = {}
            for result in failed:
                try:
                    if isinstance(result['response'], str) and result['response'].startswith('{'):
                        response_data = json.loads(result['response'])
                        error = response_data.get('error', 'Eroare necunoscuta')
                    else:
                        error = str(result['response'])[:100]
                except:
                    error = str(result['response'])[:100]
                
                error_reasons[error] = error_reasons.get(error, 0) + 1
            
            for error, count in error_reasons.items():
                print(f"   {error}: {count} ori")
        
        # Verdict
        print(f"\nVERDICT:")
        if len(successful) == 1:
            print("    SUCCES: Race condition este gestionata corect!")
            print("    Doar 1 programare a fost creata, conform asteptarilor")
            print(f"    {len(failed)} cereri au fost respinse corect")
        elif len(successful) > 1:
            print("    EROARE: Race condition detectata!")
            print(f"    {len(successful)} programari au fost create pentru acelasi interval orar")
            print("    Ar fi trebuit sa fie doar 1!")
        else:
            print("    NEASTEPTAT: Nicio programare nu a fost creata")
            print("    Acest lucru poate indica o alta problema")
        
        return len(successful) == 1

async def main():
    if len(sys.argv) > 1:
        global DOCTOR_ID, SCHEDULE_ID
        try:
            DOCTOR_ID = int(sys.argv[1])
            SCHEDULE_ID = int(sys.argv[2])
            print(f"Se foloseste configuratia din linia de comanda: Doctor {DOCTOR_ID}, Orar {SCHEDULE_ID}")
        except:
            print("Utilizare: python test_race_async.py [doctor_id] [schedule_id]")
            return False
    else:
        try:
            from test_config import DOCTOR_ID, SCHEDULE_ID
            print(f"Se foloseste configuratia auto-generata: Doctor {DOCTOR_ID}, Orar {SCHEDULE_ID}")
        except ImportError:
            print("Nu s-a gasit configuratia. Ruleaza setup_test_data.py mai intai!")
            return False
    
    tester = AsyncTester()
    
    try:
        results, duration = await tester.run_test()
        success = tester.analyze_results(results, duration)
        return success
        
    except Exception as e:
        print(f"Testul a esuat cu eroare: {e}")
        import traceback
        traceback.print_exc()
        return False

if __name__ == "__main__":
    print("Test asincron pentru race condition la programari")
    print("=" * 55)
    
    success = asyncio.run(main())
    
    if success:
        print("\nTest finalizat cu succes!")
    else:
        print("\nTestul a evidentiat probleme ce trebuie rezolvate!")
