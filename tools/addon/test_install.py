import os; os.environ['BLENDER_USER_RESOURCES']='/tmp/bluser'; os.makedirs('/tmp/bluser',exist_ok=True)
import bpy; bpy.ops.wm.read_factory_settings(use_empty=True)
import addon_utils; addon_utils.enable('bl_pkg'); print([r.module for r in bpy.context.preferences.extensions.repos], bpy.utils.user_resource('EXTENSIONS'))
print(bpy.ops.extensions.package_install_files(filepath='/home/claude/headcast/public/headcast_blender.zip',repo='user_default',enable_on_install=True))
print([a.module for a in bpy.context.preferences.addons if 'headcast' in a.module])
import sys; m=sys.modules['bl_ext.user_default.headcast']; from bl_ext.user_default.headcast import person,library,track
print('homes',track.home(),library.folder()); print(bpy.ops.headcast.new(), len(bpy.context.scene.objects)); library.write(person.current(bpy.context).users_collection[0],'Inst',None); print(library.people(),[(l.name,l.path) for l in bpy.context.preferences.filepaths.asset_libraries])
