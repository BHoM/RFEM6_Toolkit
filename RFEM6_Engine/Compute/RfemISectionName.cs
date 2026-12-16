/*
 * This file is part of the Buildings and Habitats object Model (BHoM)
 * Copyright (c) 2015 - 2027, the respective contributors. All rights reserved.
 *
 * Each contributor holds copyright over their respective contributions.
 * The project versioning (Git) records all such contribution source information.
 *
 *
 * The BHoM is free software: you can redistribute it and/or modify
 * it under the terms of the GNU Lesser General Public License as published by
 * the Free Software Foundation, either version 3.0 of the License, or
 * (at your option) any later version.
 *
 * The BHoM is distributed in the hope that it will be useful,
 * but WITHOUT ANY WARRANTY; without even the implied warranty of
 * MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE. See the
 * GNU Lesser General Public License for more details.
 *
 * You should have received a copy of the GNU Lesser General Public License
 * along with this code. If not, see <https://www.gnu.org/licenses/lgpl-3.0.html>.
 */

using System;
using System.ComponentModel;
using System.Globalization;
using BH.oM.Base.Attributes;

namespace BH.Engine.Adapters.RFEM6
{
    public static partial class Compute
    {
        /***************************************************/
        /**** Private Fields                            ****/
        /***************************************************/

        // RFEM hot-rolled flag when BHoM does not specify hot or cold forming.
        private const string DefaultHotColdFlag = "H";

        /***************************************************/
        /**** Public Methods                            ****/
        /***************************************************/

        [Description("Builds an RFEM parametric I-section name from BHoM lengths in metres.")]
        [Input("height", "Overall depth h between flange fibres.")]
        [Input("width", "Flange width b.")]
        [Input("webThickness", "Web thickness tw.")]
        [Input("flangeThickness", "Flange thickness tf.")]
        [Input("rootRadius", "Root fillet radius r1.")]
        [Input("toeRadius", "Toe fillet radius r2.")]
        [Output("rfemName", "RFEM cross-section name, for example I 300/200/10/14/12/8/H.")]
        public static string RfemISectionName(
            double height,
            double width,
            double webThickness,
            double flangeThickness,
            double rootRadius,
            double toeRadius)
        {
            return $"I {LengthMillimetresText(height)}/{LengthMillimetresText(width)}/{LengthMillimetresText(webThickness)}/{LengthMillimetresText(flangeThickness)}/{LengthMillimetresText(rootRadius)}/{LengthMillimetresText(toeRadius)}/{DefaultHotColdFlag}";
        }

        /***************************************************/
        /**** Private Methods                           ****/
        /***************************************************/

        private static string LengthMillimetresText(double length)
        {
            return ((int)Math.Round(BH.Engine.Units.Convert.ToMillimetre(length))).ToString(CultureInfo.InvariantCulture);
        }

        /***************************************************/
    }
}

