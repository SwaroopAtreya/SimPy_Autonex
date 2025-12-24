import simpy
import random
import statistics

# ==========================================
# ⚙️ CONFIGURATION (The "Control Panel")
# ==========================================
RANDOM_SEED = 42
SIM_DURATION = 480  # Shift length in minutes (8 hours)

# --- ARRIVAL PROCESS ---
# Cars arrive every 8 to 12 minutes (Average = 10 mins)
ARRIVAL_RATE = {'min': 8, 'max': 12} 

# --- STATION SETTINGS (Optimized) ---
# To see the "Broken" version, change capacities to: Cleaning=1, Primer=2, Painting=1
CLEANING_CONFIG = {'min': 15, 'max': 20, 'capacity': 2}  # Optimized: 2 Machines
PRIMER_CONFIG   = {'min': 25, 'max': 35, 'capacity': 3}  # Optimized: 3 Machines
PAINTING_CONFIG = {'min': 30, 'max': 40, 'capacity': 4}  # Optimized: 4 Machines

# Threshold to trigger a "Bottleneck Alert" in the logs
QUEUE_ALERT_THRESHOLD = 3 

# ==========================================
# 📊 DATA COLLECTION (The "Clipboard")
# ==========================================
class GlobalStats:
    """Stores all the data we need for the final report."""
    def __init__(self):
        self.cars_completed = 0
        self.total_system_time = [] # List of total times for each car
        self.bottleneck_alerts = 0
        
        # We track stats for each station separately
        self.station_stats = {
            'Cleaning': {'wait_times': [], 'max_queue': 0, 'busy_time': 0},
            'Primer':   {'wait_times': [], 'max_queue': 0, 'busy_time': 0},
            'Painting': {'wait_times': [], 'max_queue': 0, 'busy_time': 0}
        }

    def record_wait(self, station, wait_time):
        """Log how long a car waited."""
        self.station_stats[station]['wait_times'].append(wait_time)

    def record_queue_check(self, station, current_queue_len):
        """Check queue length and update max if needed."""
        if current_queue_len > self.station_stats[station]['max_queue']:
            self.station_stats[station]['max_queue'] = current_queue_len

    def record_busy_time(self, station, duration):
        """Log how long the machine was actually working."""
        self.station_stats[station]['busy_time'] += duration

# ==========================================
# 🏭 THE FACTORY MODEL
# ==========================================
class PaintShop:
    """Holds the SimPy Environment and the Machine Resources."""
    def __init__(self, env, stats):
        self.env = env
        self.stats = stats
        # SimPy Resources represent our machines. 
        # They automatically handle the queue (FIFO logic).
        self.cleaning = simpy.Resource(env, capacity=CLEANING_CONFIG['capacity'])
        self.primer   = simpy.Resource(env, capacity=PRIMER_CONFIG['capacity'])
        self.painting = simpy.Resource(env, capacity=PAINTING_CONFIG['capacity'])

def process_station(env, car_id, station_name, resource, duration_config, stats):
    """
    Generic logic for ANY station. 
    Steps: Check Queue -> Request Machine -> Wait -> Work -> Leave.
    """
    arrival_time = env.now
    
    # 1. BOTTLENECK CHECK
    current_q = len(resource.queue)
    stats.record_queue_check(station_name, current_q)
    
    if current_q > QUEUE_ALERT_THRESHOLD:
        # Only count alerts, don't spam print during optimized run
        stats.bottleneck_alerts += 1
        # Optional: Uncomment below to see alerts in real-time
        # print(f"⚠️ ALERT: {station_name} queue is {current_q} at {env.now:.2f}")

    # 2. REQUEST MACHINE
    # 'with' statement handles the Request AND the Release automatically
    with resource.request() as req:
        yield req  # <--- WAITING HAPPENS HERE (SimPy pauses the car)
        
        # 3. WORK STARTED
        wait_time = env.now - arrival_time
        stats.record_wait(station_name, wait_time)
        
        # Calculate how long the job takes
        process_time = random.uniform(duration_config['min'], duration_config['max'])
        yield env.timeout(process_time) # <--- WORK HAPPENS HERE (Time passes)
        
        # 4. WORK FINISHED
        stats.record_busy_time(station_name, process_time)

def car_process(env, car_id, shop):
    """The lifecycle of a single car: Arrive -> Clean -> Primer -> Paint -> Exit."""
    arrival_time = env.now
    
    # Step 1: Cleaning
    yield from process_station(env, car_id, 'Cleaning', shop.cleaning, CLEANING_CONFIG, shop.stats)
    
    # Step 2: Primer
    yield from process_station(env, car_id, 'Primer', shop.primer, PRIMER_CONFIG, shop.stats)
    
    # Step 3: Painting
    yield from process_station(env, car_id, 'Painting', shop.painting, PAINTING_CONFIG, shop.stats)

    # Done!
    total_time = env.now - arrival_time
    shop.stats.cars_completed += 1
    shop.stats.total_system_time.append(total_time)
    print(f"✅ [{env.now:.2f}] Car {car_id}: COMPLETED. Time in system: {total_time:.2f}m")

def arrival_generator(env, shop):
    """Creates cars until the shift ends."""
    car_id = 0
    while True:
        # Stop creating cars after 8 hours (480 mins)
        if env.now >= SIM_DURATION:
            print(f"🛑 [{env.now:.2f}] SHIFT ENDED. No new arrivals. Draining system...")
            break

        # Wait for the next car
        inter_arrival = random.uniform(ARRIVAL_RATE['min'], ARRIVAL_RATE['max'])
        yield env.timeout(inter_arrival)

        # Create the car
        car_id += 1
        env.process(car_process(env, car_id, shop))

# ==========================================
# 📑 REPORTING
# ==========================================
def print_final_report(stats, end_time):
    print("\n" + "="*50)
    print(f"=== PAINT SHOP SIMULATION REPORT ===")
    print(f"Shift Duration: {SIM_DURATION} min | Total Run Time: {end_time:.2f} min")
    print(f"Total Cars Produced: {stats.cars_completed}")
    
    avg_time = statistics.mean(stats.total_system_time) if stats.total_system_time else 0
    print(f"Avg Time Per Car: {avg_time:.2f} min")
    print("-" * 50)

    for name, data in stats.station_stats.items():
        avg_wait = statistics.mean(data['wait_times']) if data['wait_times'] else 0
        
        # Get capacity for utilization calc
        if name == 'Cleaning': caps = CLEANING_CONFIG['capacity']
        elif name == 'Primer': caps = PRIMER_CONFIG['capacity']
        elif name == 'Painting': caps = PAINTING_CONFIG['capacity']

        # Utilization = Total Work Time / (Shift Time * Machines)
        utilization = (data['busy_time'] / (SIM_DURATION * caps)) * 100
        
        print(f"Station: {name} ({caps} Machines)")
        print(f"  - Utilization: {utilization:.2f}%")
        print(f"  - Avg Wait Time: {avg_wait:.2f} min")
        print(f"  - Max Queue: {data['max_queue']}")
    
    print("-" * 50)
    print(f"Bottleneck Alerts: {stats.bottleneck_alerts}")
    print("="*50)

# ==========================================
# 🚀 MAIN EXECUTION
# ==========================================
if __name__ == "__main__":
    random.seed(RANDOM_SEED)  # Fix seed for reproducible results
    
    # 1. Setup Environment
    env = simpy.Environment()
    stats = GlobalStats()
    shop = PaintShop(env, stats)
    
    # 2. Start the "Car Creator"
    env.process(arrival_generator(env, shop))
    
    # 3. Run until all cars are done
    env.run()
    
    # 4. Show results
    print_final_report(stats, env.now)