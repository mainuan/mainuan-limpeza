#!/bin/sh
# Constrói o pacote DEB da MAINUAN LIMPEZA a partir desta pasta.
# Uso: ./build-deb.sh   ->  dist/mainuan-limpeza_<versão>_all.deb
set -e
cd "$(dirname "$0")"
VERSION=$(sed -n 's/^Version: //p' debian/control)
BUILD=$(mktemp -d)
trap 'rm -rf "$BUILD"' EXIT
mkdir -p "$BUILD/pkg/DEBIAN" dist
cp -r usr "$BUILD/pkg/"
find "$BUILD/pkg" -name __pycache__ -prune -exec rm -rf {} \;
cp debian/control debian/postinst debian/postrm debian/preinst "$BUILD/pkg/DEBIAN/"
find "$BUILD/pkg" -type d -exec chmod 755 {} \;
find "$BUILD/pkg" -type f -exec chmod 644 {} \;
chmod 755 "$BUILD/pkg/usr/bin/mainuan-limpeza" \
          "$BUILD/pkg/usr/lib/mainuan-limpeza/app.py" \
          "$BUILD/pkg/usr/lib/mainuan-limpeza/helper.py" \
          "$BUILD/pkg/DEBIAN/postinst" "$BUILD/pkg/DEBIAN/postrm" "$BUILD/pkg/DEBIAN/preinst"
SIZE=$(du -sk "$BUILD/pkg/usr" | cut -f1)
sed -i "s/^Section: /Installed-Size: $SIZE\nSection: /" "$BUILD/pkg/DEBIAN/control"
(cd "$BUILD/pkg" && find usr -type f -exec md5sum {} \; > DEBIAN/md5sums)
dpkg-deb --root-owner-group -Zxz --build "$BUILD/pkg" "dist/mainuan-limpeza_${VERSION}_all.deb"
echo "Pacote criado: dist/mainuan-limpeza_${VERSION}_all.deb"
