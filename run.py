from app import create_app # imports factory from the app/ package

app = create_app() # stamps out our app instance

import os

if __name__ == "__main__":
    app.run(debug=os.getenv('FLASK_DEBUG', 'false').lower() == 'true', port=5001)