import os
import json
from flask import Flask, request, jsonify
from pymongo import MongoClient
from bson.objectid import ObjectId
import subprocess
import logging

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)

# --- Configuration ---
MONGO_URI = os.environ.get('MONGO_URI', 'mongodb://localhost:27017/')
DB_NAME = 'task_db'
COLLECTION_NAME = 'tasks'

# Setup MongoDB Connection
try:
    client = MongoClient(MONGO_URI)
    db = client[DB_NAME]
    tasks_collection = db[COLLECTION_NAME]
    logging.info(f"Successfully connected to MongoDB at {MONGO_URI}")
except Exception as e:
    logging.error(f"Failed to connect to MongoDB: {e}")
    # In a real app, you would handle this more gracefully

# --- API Endpoints (Task Management CRUD) ---

@app.route('/api/v1/tasks', methods=['POST'])
def create_task():
    """Create a new task."""
    task_data = request.json
    if not task_data or 'title' not in task_data:
        return jsonify({"error": "Missing 'title' in request body"}), 400
    
    # Insert task; MongoDB generates the _id
    result = tasks_collection.insert_one(task_data)
    task_data['_id'] = str(result.inserted_id)
    return jsonify(task_data), 201

@app.route('/api/v1/tasks', methods=['GET'])
def get_all_tasks():
    """Read all tasks."""
    tasks = []
    for task in tasks_collection.find():
        task['_id'] = str(task['_id'])
        tasks.append(task)
    return jsonify(tasks), 200

@app.route('/api/v1/tasks/search', methods=['GET'])
def search_tasks():
    """Search tasks by title or status."""
    query = request.args.get('query', '')
    if not query:
        return jsonify({"error": "Missing 'query' parameter"}), 400

    # Case-insensitive search on title OR status
    search_criteria = {
        "$or": [
            {"title": {"$regex": query, "$options": "i"}},
            {"status": {"$regex": query, "$options": "i"}}
        ]
    }
    
    tasks = []
    for task in tasks_collection.find(search_criteria):
        task['_id'] = str(task['_id'])
        tasks.append(task)
    return jsonify(tasks), 200

# --- Command Execution Endpoint (Task 1 requirement - Kubernetes API part) ---

@app.route('/api/v1/commands', methods=['POST'])
def execute_command():
    """
    Programmatically creates a K8s pod and runs a command inside it.
    This requires the `kubernetes` Python client library and Kube config access.
    """
    if not request.json or 'command' not in request.json:
        return jsonify({"error": "Missing 'command' in request body"}), 400
    
    command = request.json['command']
    
    # This is a simplified, non-robust, and synchronous implementation.
    # A robust solution needs async handling and proper K8s API client usage.
    
    try:
        # 1. Load Kubernetes Configuration
        from kubernetes import client as k8s_client, config
        config.load_kube_config()
        v1 = k8s_client.CoreV1Api()
        
        pod_name = f"cmd-runner-{ObjectId()}"
        namespace = "default"
        
        # 2. Define the Pod manifest (busybox image)
        pod_manifest = {
            'apiVersion': 'v1',
            'kind': 'Pod',
            'metadata': {'name': pod_name},
            'spec': {
                'containers': [{
                    'name': 'busybox-container',
                    'image': 'busybox:latest',
                    'command': ['sh', '-c'],
                    'args': [command]
                }],
                'restartPolicy': 'OnFailure'
            }
        }
        
        # 3. Create the Pod
        v1.create_namespaced_pod(body=pod_manifest, namespace=namespace)
        
        # 4. Wait for completion and get logs (simplified/synchronous wait)
        # In production, use a Watcher for async status updates
        import time
        for _ in range(10): # Max wait 10 seconds
            time.sleep(1)
            pod_status = v1.read_namespaced_pod_status(name=pod_name, namespace=namespace).status.phase
            if pod_status in ['Succeeded', 'Failed']:
                break
        
        # 5. Get Pod Logs
        logs = v1.read_namespaced_pod_log(name=pod_name, namespace=namespace)
        
        # 6. Delete the Pod
        v1.delete_namespaced_pod(name=pod_name, namespace=namespace, body=k8s_client.V1DeleteOptions())
        
        return jsonify({
            "command": command,
            "status": pod_status,
            "output": logs
        }), 200
    
    except ImportError:
        # Handle case where kubernetes client is not installed
        return jsonify({
            "error": "Kubernetes client not installed or configured. Cannot execute command.",
            "details": "Install: pip install kubernetes"
        }), 500
    except Exception as e:
        return jsonify({"error": f"Kubernetes API error: {str(e)}"}), 500


if __name__ == '__main__':
    # Add dependency installation note for the user
    logging.info("To run this, ensure you have dependencies: pip install Flask pymongo python-dotenv kubernetes")
    app.run(debug=True, host='0.0.0.0', port=5000)