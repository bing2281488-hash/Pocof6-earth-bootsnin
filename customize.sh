SKIPUNZIP=1

ui_print "- Установка бутанимации 'Земля в космосе' для POCO F6..."

TARGETS="
/system/media/bootanimation.zip
/product/media/bootanimation.zip
/system_ext/media/bootanimation.zip
"

FOUND=0
for target in $TARGETS; do
  if [ -f "$target" ] || [ -d "$(dirname "$target")" ]; then
    mkdir -p "$MODPATH$(dirname "$target")"
    cp -f "$ZIPPATH" "$MODPATH$target"
    set_perm "$MODPATH$target" 0 0 0644
    ui_print "  -> Заменен: $target"
    FOUND=1
  fi
done

if [ "$FOUND" -eq 0 ]; then
  mkdir -p "$MODPATH/product/media"
  cp -f "$ZIPPATH" "$MODPATH/product/media/bootanimation.zip"
  set_perm "$MODPATH/product/media/bootanimation.zip" 0 0 0644
  ui_print "  -> Создан: /product/media/bootanimation.zip"
fi

set_perm_recursive "$MODPATH" 0 0 0755 0644
ui_print "- Готово! Перезагрузи устройство, чтобы увидеть анимацию."
