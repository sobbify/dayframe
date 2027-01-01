#!/data/data/com.termux/files/usr/bin/sh
# Run on the TERMUX side.
mkdir -p ~/.termux/boot
cat > ~/.termux/boot/dayframe <<'X'
#!/data/data/com.termux/files/usr/bin/sh
termux-wake-lock
proot-distro login debian -- sh /root/dayframe/run.sh > ~/dayframe.log 2>&1
X
chmod +x ~/.termux/boot/dayframe
echo "Installed. Open the Termux:Boot app once."
