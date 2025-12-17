import sys
import os
import yaml
import subprocess
import threading
import logging
from datetime import datetime
from flask import Flask, render_template, request, jsonify, url_for
from dotenv import load_dotenv

from command_manager import CommandManager
from api_service import APIService

# Load environment variables from .env file
load_dotenv()

# Create Flask application
app = Flask(__name__)

# Configure logging
logging.basicConfig(
    filename='adb_tester.log',
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

# Global variables
base_dir = os.path.dirname(os.path.abspath(__file__))
config = None
command_manager = None
api_service = None

# Initialize the application
def initialize_app():
    global config, command_manager, api_service
    
    # Load configuration
    with open(os.path.join(base_dir, 'config.yaml'), 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
    
    # Initialize services
    command_manager = CommandManager(config, base_dir)
    api_service = APIService(config)

# Command execution thread class
class ADBCommandThread(threading.Thread):
    def __init__(self, command, callback):
        threading.Thread.__init__(self)
        self.command = command
        self.callback = callback
        self.result = {"output": "", "error": ""}
    
    def run(self):
        try:
            process = subprocess.Popen(
                self.command, shell=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, bufsize=1, encoding='utf-8'
            )
            
            # Read standard output
            while True:
                output = process.stdout.readline()
                if output == '' and process.poll() is not None:
                    break
                if output:
                    self.result["output"] += output.strip() + "\n"
            
            # Read standard error
            while True:
                error_line = process.stderr.readline()
                if error_line == '' and process.poll() is not None:
                    break
                if error_line:
                    self.result["error"] += error_line.strip() + "\n"
            
        except Exception as e:
            self.result["error"] += f"执行命令时发生错误: {str(e)}" + "\n"
            logging.error(f"ADB命令执行异常: {self.command}", exc_info=True)
        finally:
            self.callback(self.result)

# Routes
@app.route('/')
def index():
    commands_by_category = command_manager.get_commands_by_category()
    return render_template('index.html', commands_by_category=commands_by_category)

@app.route('/command/<int:command_id>')
def command_detail(command_id):
    command = command_manager.get_command_by_id(command_id)
    if not command:
        return render_template('error.html', message='命令不存在'), 404
    return render_template('command.html', command=command)

@app.route('/execute', methods=['POST'])
def execute_command():
    command_text = request.form.get('command')
    if not command_text:
        return jsonify({'success': False, 'error': '命令不能为空'})
    
    def handle_result(result):
        # This callback will be called when the command execution is done
        pass
    
    # Create and start a new thread for command execution
    thread = ADBCommandThread(command_text, handle_result)
    thread.start()
    thread.join()  # Wait for the command to complete
    
    return jsonify({
        'success': True,
        'command': command_text,
        'output': thread.result['output'],
        'error': thread.result['error']
    })

@app.route('/search', methods=['GET', 'POST'])
def search():
    if request.method == 'POST':
        query = request.form.get('query', '')
        if query:
            results = command_manager.search_commands(query)
            return render_template('search_results.html', query=query, results=results)
        return render_template('search.html', query='', results=[])
    else:
        query = request.args.get('query', '')
        return render_template('search.html', query=query, results=[])

@app.route('/ai_search', methods=['POST'])
def ai_search():
    query = request.form.get('query', '')
    if not query:
        return jsonify({'success': False, 'error': '搜索内容不能为空'})
    
    results = api_service.search_adb_command(query)
    if results['success']:
        return render_template('ai_search_results.html', query=query, commands=results['commands'])
    else:
        return render_template('ai_search_results.html', query=query, commands=[], error=results['error'])

@app.route('/api_key', methods=['GET', 'POST'])
def api_key():
    if request.method == 'POST':
        new_key = request.form.get('api_key', '')
        if new_key:
            # Update API key in config
            config['api']['key'] = new_key
            with open(os.path.join(base_dir, 'config.yaml'), 'w', encoding='utf-8') as f:
                yaml.dump(config, f, default_flow_style=False, allow_unicode=True)
            
            # Update API service
            api_service.update_api_key(new_key)
            return render_template('api_key.html', success=True, message='API密钥已更新')
        return render_template('api_key.html', success=False, message='API密钥不能为空')
    else:
        return render_template('api_key.html')

@app.route('/refresh_commands')
def refresh_commands():
    try:
        # Refresh commands
        command_manager.load_initial_commands(force_reload=True)
        return jsonify({'success': True, 'message': '命令已刷新'})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)})

if __name__ == '__main__':
    initialize_app()
    app.run(debug=True, host='0.0.0.0', port=5000)
