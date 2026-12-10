from flask import Flask, request, jsonify, render_template, session, redirect, url_for
from flask_cors import CORS
from pymongo import MongoClient
from bson.objectid import ObjectId
import datetime
import os

app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'clave_secreta_siri')
CORS(app)

# ==========================================
# CONEXIÓN A MONGODB ATLAS
# ==========================================
MONGO_URI = os.environ.get("MONGO_URI")
client = MongoClient(MONGO_URI)
db = client["reportestec"]

# ==========================================
# FUNCIONES AUXILIARES
# ==========================================
def filtro_nc(nc):
    nc_str = str(nc).strip()
    if nc_str.isdigit():
        return {"numerocontrol": {"$in": [nc_str, int(nc_str)]}}
    return {"numerocontrol": nc_str}

def formatear_fecha(fecha):
    if isinstance(fecha, datetime.datetime):
        return fecha.strftime('%Y-%m-%d %H:%M')
    return str(fecha)[:16] if fecha else ''

def limpiar_eliminados_vencidos():
    ahora = datetime.datetime.now()
    db.reportes.delete_many({'fecha_eliminacion': {'$lte': ahora}})
    db.reportes_personalizados.delete_many({'fecha_eliminacion': {'$lte': ahora}})

def detectar_departamento(texto):
    t = str(texto).lower()

    # 1. Coordinación de TIC's
    if ('internet' in t or 'pantalla' in t or 'hdmi' in t or
        'plataforma' in t or 'clases en línea' in t or 'clases en linea' in t or
        'red' in t or 'wifi' in t or 'proyector' in t):
        return 'tics'

    # 2. Coordinación de Actividades Extraescolares y Desarrollo Académico
    elif ('cafetería' in t or 'cafeteria' in t or 'microondas' in t or
          'crédito' in t or 'credito' in t or 'cultural' in t or
          'deportivo' in t or 'torneo' in t or 'asesoría' in t or 'asesoria' in t):
        return 'extraescolares'

    # 3. Servicios Generales, Mantenimiento, Infraestructura y Limpieza
    else:
        return 'servicios_generales'

# ==========================================
# RUTAS DE PÁGINAS WEB (HTML)
# ==========================================
@app.route('/')
def index():
    if 'numerocontrol' in session:
        return redirect(url_for('dashboard'))
    return render_template('index.html')

@app.route('/dashboard')
def dashboard():
    if 'numerocontrol' not in session:
        return redirect(url_for('index'))

    num_control = session.get('numerocontrol')
    rol = session.get('rol')
    nombre_completo = "Usuario no encontrado"

    try:
        if rol == 'admin':
            doc = db.directivos.find_one(filtro_nc(num_control))
            if doc:
                nombre_completo = doc.get('nombre', nombre_completo)
        else:
            doc = db.usuarios.find_one(filtro_nc(num_control))
            if doc:
                nombre_completo = doc.get('nombrecomp', nombre_completo)
    except Exception as e:
        print(f"Error al obtener el nombre: {e}")

    return render_template('dashboard.html',
                           rol=rol,
                           nombre_usuario=nombre_completo,
                           numerocontrol=num_control)

@app.route('/reporte')
def reporte():
    if 'numerocontrol' not in session:
        return redirect(url_for('index'))
    return render_template('reporte.html')

@app.route('/reporte_personalizado')
def reporte_personalizado():
    if 'numerocontrol' not in session:
        return redirect(url_for('index'))
    return render_template('reporte_personalizado.html')

@app.route('/historial')
def vista_historial():
    if 'numerocontrol' not in session:
        return redirect(url_for('index'))
    if session.get('rol') != 'admin':
        return "Acceso denegado. Solo los directivos pueden ver el historial global.", 403

    depto_admin = session.get('departamento', 'General')
    return render_template('historial.html', departamento_admin=depto_admin)

@app.route('/cambiar_pwd')
def cambiar_pwd():
    if 'numerocontrol' not in session:
        return redirect(url_for('index'))
    return render_template('cambiar_pwd.html')

@app.route('/mis_quejas')
def mis_quejas():
    if 'numerocontrol' not in session:
        return redirect(url_for('index'))
    return render_template('mis_quejas.html', rol=session.get('rol'))

@app.route('/logout')
def logout():
    session.clear()
    return redirect(url_for('index'))

# ==========================================
# VISTAS POR DEPARTAMENTO (SOLO DIRECTIVOS)
# ==========================================
@app.route('/depto_servicios')
def vista_depto_servicios():
    if 'numerocontrol' not in session:
        return redirect(url_for('index'))
    if session.get('rol') != 'admin':
        return "Acceso denegado. Solo los directivos pueden ver esta sección.", 403
    return render_template('depto_servicios.html')

@app.route('/depto_tics')
def vista_depto_tics():
    if 'numerocontrol' not in session:
        return redirect(url_for('index'))
    if session.get('rol') != 'admin':
        return "Acceso denegado. Solo los directivos pueden ver esta sección.", 403
    return render_template('depto_tics.html')

@app.route('/depto_extraescolares')
def vista_depto_extraescolares():
    if 'numerocontrol' not in session:
        return redirect(url_for('index'))
    if session.get('rol') != 'admin':
        return "Acceso denegado. Solo los directivos pueden ver esta sección.", 403
    return render_template('depto_extraescolares.html')

# ==========================================
# RUTAS DE API (LÓGICA)
# ==========================================
@app.route('/api/login', methods=['POST'])
def api_login():
    datos = request.json
    num_control = str(datos.get('numerocontrol', '')).strip()
    password = str(datos.get('password', '')).strip()

    try:
        admin = db.directivos.find_one(filtro_nc(num_control))
        if admin and str(admin.get('password', '')).strip() == password:
            session['numerocontrol'] = num_control
            session['rol'] = 'admin'
            session['departamento'] = admin.get('departamento', 'General')
            return jsonify({'status': 'success', 'redirect': '/dashboard'})

        usuario = db.usuarios.find_one(filtro_nc(num_control))
        if usuario and str(usuario.get('password', '')).strip() == password:
            session['numerocontrol'] = num_control
            session['rol'] = 'usuario'
            return jsonify({'status': 'success', 'redirect': '/dashboard'})

        return jsonify({'status': 'error', 'message': 'Número de control o NIP incorrectos.'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/guardar_reporte', methods=['POST'])
def guardar_reporte():
    if 'numerocontrol' not in session:
        return jsonify({'status': 'error', 'message': 'Sesión expirada. Vuelve a iniciar sesión.'}), 401

    try:
        datos = request.json
        edificio = datos.get('edificio')
        descripcion = datos.get('descripcion')
        urgencia = datos.get('urgencia', 'Baja')

        db.reportes.insert_one({
            'numerocontrol': session.get('numerocontrol'),
            'incidencia': f"[{edificio}] {descripcion}",
            'frecuencia': '1 vez',
            'riesgo': urgencia.capitalize(),
            'fecha_reporte': datetime.datetime.now(),
            'estado': 'Pendiente',
            'departamento_destino': detectar_departamento(descripcion)
        })
        return jsonify({'status': 'success', 'message': 'Reporte enviado con éxito.'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/guardar_personalizado', methods=['POST'])
def guardar_personalizado():
    if 'numerocontrol' not in session:
        return jsonify({'status': 'error', 'message': 'Sesión expirada.'}), 401

    try:
        datos = request.json
        depto_elegido = datos.get('departamento_destino') or detectar_departamento(datos.get('descripcion_detallada', ''))

        db.reportes_personalizados.insert_one({
            'numerocontrol': session.get('numerocontrol'),
            'edificio_zona': datos.get('edificio_zona'),
            'descripcion_detallada': datos.get('descripcion_detallada'),
            'riesgo': datos.get('riesgo'),
            'fecha_reporte': datetime.datetime.now(),
            'estado': 'Pendiente',
            'departamento_destino': depto_elegido
        })
        return jsonify({'status': 'success', 'message': 'Queja personalizada registrada exitosamente.'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/historial', methods=['GET'])
def obtener_historial():
    if session.get('rol') != 'admin':
        return jsonify({'status': 'error', 'message': 'Acceso denegado. Solo directivos.'}), 403

    try:
        limpiar_eliminados_vencidos()
        usuarios_map = {str(u.get('numerocontrol', '')).strip(): u for u in db.usuarios.find()}
        directivos_map = {str(d.get('numerocontrol', '')).strip(): d for d in db.directivos.find()}

        reportes = []

        for r in db.reportes.find():
            nc = str(r.get('numerocontrol', '')).strip()
            u = usuarios_map.get(nc)
            d = directivos_map.get(nc)
            fecha_elim = r.get('fecha_eliminacion')
            reportes.append({
                'id': str(r['_id']),
                'numerocontrol': nc,
                'nombre_usuario': (u.get('nombrecomp') if u else None) or (d.get('nombre') if d else 'Usuario no registrado'),
                'departamento': (u.get('carrera') if u else None) or (d.get('departamento') if d else 'N/A'),
                'descripcion': r.get('incidencia', ''),
                'riesgo': r.get('riesgo', 'Media'),
                'estado': r.get('estado', 'Pendiente'),
                'fecha': formatear_fecha(r.get('fecha_reporte')),
                'tipo': 'Normal',
                'en_papelera': bool(fecha_elim),
                'fecha_eliminacion': formatear_fecha(fecha_elim) if fecha_elim else ''
            })

        for rp in db.reportes_personalizados.find():
            nc = str(rp.get('numerocontrol', '')).strip()
            u = usuarios_map.get(nc)
            d = directivos_map.get(nc)
            fecha_elim = rp.get('fecha_eliminacion')
            reportes.append({
                'id': str(rp['_id']),
                'numerocontrol': nc,
                'nombre_usuario': (u.get('nombrecomp') if u else None) or (d.get('nombre') if d else 'Usuario no registrado'),
                'departamento': (u.get('carrera') if u else None) or (d.get('departamento') if d else 'N/A'),
                'descripcion': rp.get('descripcion_detallada', ''),
                'riesgo': rp.get('riesgo', 'Media'),
                'estado': rp.get('estado', 'Pendiente'),
                'fecha': formatear_fecha(rp.get('fecha_reporte')),
                'tipo': 'Personalizada',
                'en_papelera': bool(fecha_elim),
                'fecha_eliminacion': formatear_fecha(fecha_elim) if fecha_elim else ''
            })

        reportes.sort(key=lambda x: x['fecha'], reverse=True)
        return jsonify({'status': 'success', 'data': reportes})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/reportes_depto/<depto>', methods=['GET'])
def api_reportes_depto(depto):
    if session.get('rol') != 'admin':
        return jsonify({'status': 'error', 'message': 'Acceso denegado.'}), 403

    try:
        limpiar_eliminados_vencidos()
        usuarios_map = {str(u.get('numerocontrol', '')).strip(): u for u in db.usuarios.find()}
        directivos_map = {str(d.get('numerocontrol', '')).strip(): d for d in db.directivos.find()}
        reportes = []

        for r in db.reportes.find():
            desc = r.get('incidencia', '')
            depto_reporte = r.get('departamento_destino') or detectar_departamento(desc)
            if depto_reporte == depto:
                nc = str(r.get('numerocontrol', '')).strip()
                u = usuarios_map.get(nc)
                d = directivos_map.get(nc)
                fecha_elim = r.get('fecha_eliminacion')
                reportes.append({
                    'id': str(r['_id']),
                    'numerocontrol': nc,
                    'nombre_usuario': (u.get('nombrecomp') if u else None) or (d.get('nombre') if d else 'Usuario no registrado'),
                    'descripcion': desc,
                    'riesgo': r.get('riesgo', 'Media'),
                    'estado': r.get('estado', 'Pendiente'),
                    'fecha': formatear_fecha(r.get('fecha_reporte')),
                    'tipo': 'Normal',
                    'en_papelera': bool(fecha_elim),
                    'fecha_eliminacion': formatear_fecha(fecha_elim) if fecha_elim else ''
                })

        for rp in db.reportes_personalizados.find():
            desc = rp.get('descripcion_detallada', '')
            depto_reporte = rp.get('departamento_destino') or detectar_departamento(desc)
            if depto_reporte == depto:
                nc = str(rp.get('numerocontrol', '')).strip()
                u = usuarios_map.get(nc)
                d = directivos_map.get(nc)
                fecha_elim = rp.get('fecha_eliminacion')
                reportes.append({
                    'id': str(rp['_id']),
                    'numerocontrol': nc,
                    'nombre_usuario': (u.get('nombrecomp') if u else None) or (d.get('nombre') if d else 'Usuario no registrado'),
                    'descripcion': desc,
                    'riesgo': rp.get('riesgo', 'Media'),
                    'estado': rp.get('estado', 'Pendiente'),
                    'fecha': formatear_fecha(rp.get('fecha_reporte')),
                    'tipo': 'Personalizada',
                    'en_papelera': bool(fecha_elim),
                    'fecha_eliminacion': formatear_fecha(fecha_elim) if fecha_elim else ''
                })

        reportes.sort(key=lambda x: x['fecha'], reverse=True)
        return jsonify({'status': 'success', 'data': reportes})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/cambiar_password', methods=['POST'])
def api_cambiar_password():
    if 'numerocontrol' not in session:
        return jsonify({'status': 'error', 'message': 'Sesión expirada. Vuelve a iniciar sesión.'}), 401

    datos = request.json
    pass_actual = str(datos.get('pass_actual', '')).strip()
    pass_nueva = str(datos.get('pass_nueva', '')).strip()

    num_control = session.get('numerocontrol')
    coleccion = db.directivos if session.get('rol') == 'admin' else db.usuarios

    try:
        usuario = coleccion.find_one(filtro_nc(num_control))
        if usuario and str(usuario.get('password', '')).strip() == pass_actual:
            coleccion.update_one({'_id': usuario['_id']}, {'$set': {'password': pass_nueva}})
            return jsonify({'status': 'success', 'message': 'Contraseña actualizada con éxito.'})
        return jsonify({'status': 'error', 'message': 'La contraseña actual es incorrecta.'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/mis_quejas', methods=['GET'])
def api_mis_quejas():
    if 'numerocontrol' not in session:
        return jsonify({'status': 'error', 'message': 'Sesión expirada.'}), 401

    nc = session.get('numerocontrol')
    try:
        limpiar_eliminados_vencidos()
        reportes = []
        for r in db.reportes.find(filtro_nc(nc)):
            fecha_elim = r.get('fecha_eliminacion')
            reportes.append({
                'id': str(r['_id']),
                'descripcion': r.get('incidencia', ''),
                'riesgo': r.get('riesgo', 'Media'),
                'estado': r.get('estado', 'Pendiente'),
                'fecha': formatear_fecha(r.get('fecha_reporte')),
                'tipo': 'Normal',
                'en_papelera': bool(fecha_elim),
                'fecha_eliminacion': formatear_fecha(fecha_elim) if fecha_elim else ''
            })

        for rp in db.reportes_personalizados.find(filtro_nc(nc)):
            fecha_elim = rp.get('fecha_eliminacion')
            reportes.append({
                'id': str(rp['_id']),
                'descripcion': rp.get('descripcion_detallada', ''),
                'riesgo': rp.get('riesgo', 'Media'),
                'estado': rp.get('estado', 'Pendiente'),
                'fecha': formatear_fecha(rp.get('fecha_reporte')),
                'tipo': 'Personalizada',
                'en_papelera': bool(fecha_elim),
                'fecha_eliminacion': formatear_fecha(fecha_elim) if fecha_elim else ''
            })

        reportes.sort(key=lambda x: x['fecha'], reverse=True)
        return jsonify({'status': 'success', 'data': reportes})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/modificar_queja', methods=['POST'])
def modificar_queja():
    if 'numerocontrol' not in session:
        return jsonify({'status': 'error', 'message': 'No autorizado'}), 401

    datos = request.json
    id_queja = datos.get('id')
    tipo = datos.get('tipo')
    nueva_desc = datos.get('descripcion')
    nuevo_riesgo = datos.get('riesgo')
    nc = session.get('numerocontrol')

    try:
        filtro = {'_id': ObjectId(id_queja), **filtro_nc(nc)}
        if tipo == 'Normal':
            db.reportes.update_one(filtro, {'$set': {
                'incidencia': nueva_desc,
                'riesgo': nuevo_riesgo,
                'fecha_reporte': datetime.datetime.now()
            }})
        else:
            db.reportes_personalizados.update_one(filtro, {'$set': {
                'descripcion_detallada': nueva_desc,
                'riesgo': nuevo_riesgo,
                'fecha_reporte': datetime.datetime.now()
            }})
        return jsonify({'status': 'success', 'message': 'Reporte actualizado.'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/modificar_queja_admin', methods=['POST'])
def modificar_queja_admin():
    if session.get('rol') != 'admin':
        return jsonify({'status': 'error', 'message': 'Solo los directivos pueden gestionar reportes.'}), 403

    datos = request.json
    id_queja = datos.get('id')
    tipo = datos.get('tipo')
    nueva_desc = datos.get('descripcion')
    nuevo_riesgo = datos.get('riesgo')
    nuevo_estado = datos.get('estado')

    try:
        filtro = {'_id': ObjectId(id_queja)}
        if tipo == 'Normal':
            db.reportes.update_one(filtro, {'$set': {
                'incidencia': nueva_desc,
                'riesgo': nuevo_riesgo,
                'estado': nuevo_estado,
                'fecha_reporte': datetime.datetime.now()
            }})
        else:
            db.reportes_personalizados.update_one(filtro, {'$set': {
                'descripcion_detallada': nueva_desc,
                'riesgo': nuevo_riesgo,
                'estado': nuevo_estado,
                'fecha_reporte': datetime.datetime.now()
            }})
        return jsonify({'status': 'success', 'message': 'Estado actualizado.'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/eliminar_queja', methods=['POST'])
def eliminar_queja():
    if session.get('rol') != 'admin':
        return jsonify({'status': 'error', 'message': 'Solo los directivos pueden eliminar reportes.'}), 403

    datos = request.json
    id_queja = datos.get('id')
    tipo = datos.get('tipo')

    try:
        filtro = {'_id': ObjectId(id_queja)}
        fecha_borrado = datetime.datetime.now() + datetime.timedelta(days=3)
        if tipo == 'Normal':
            db.reportes.update_one(filtro, {'$set': {'fecha_eliminacion': fecha_borrado}})
        else:
            db.reportes_personalizados.update_one(filtro, {'$set': {'fecha_eliminacion': fecha_borrado}})
        return jsonify({'status': 'success', 'message': 'Reporte programado para eliminarse en 3 días.'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

@app.route('/api/cancelar_eliminacion', methods=['POST'])
def cancelar_eliminacion():
    if session.get('rol') != 'admin':
        return jsonify({'status': 'error', 'message': 'Solo los directivos pueden cancelar el borrado.'}), 403

    datos = request.json
    id_queja = datos.get('id')
    tipo = datos.get('tipo')

    try:
        filtro = {'_id': ObjectId(id_queja)}
        if tipo == 'Normal':
            db.reportes.update_one(filtro, {'$unset': {'fecha_eliminacion': ''}})
        else:
            db.reportes_personalizados.update_one(filtro, {'$unset': {'fecha_eliminacion': ''}})
        return jsonify({'status': 'success', 'message': 'Borrado cancelado. El reporte fue restaurado.'})
    except Exception as e:
        return jsonify({'status': 'error', 'message': str(e)}), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=True)