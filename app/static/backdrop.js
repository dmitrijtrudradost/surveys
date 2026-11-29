(function () {
  var fabric = document.querySelector(".backdrop-fabric");
  if (!fabric) {
    return;
  }
  var x = (Math.random() * 16 - 8).toFixed(1);
  var y = (Math.random() * 14 - 7).toFixed(1);
  fabric.style.setProperty("--fabric-x", x + "%");
  fabric.style.setProperty("--fabric-y", y + "%");
})();
